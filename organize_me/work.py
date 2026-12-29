"""The work folder, and the rules that every long job follows.

One job at a time. It can stop at any moment and go on later, it waits out the quiet hours, and it stays inside a
size limit. Nothing here deletes a file, because some shared folders refuse that.
"""
import json
import os
import shutil
import signal
import socket
import threading
import time
from datetime import datetime
from pathlib import Path

from . import closed, inventory

TELL_AGAIN = 15 * 60        # seconds between two words while it waits for the quiet hours to end
DEFAULTS = {"pause": "02:30-06:00", "timezone": "", "max_gb": "5", "cloud_names": "no", "series_names": "yes"}
STALE = 60  # seconds without a sign of life before another computer's job counts as gone


class Stopped(Exception):
    """The job ended early, everything so far is saved, and the same command goes on from here."""


class Refused(Exception):
    """The job must not start."""


def read_json(path):
    try:
        return json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def request_stop(work):
    (Path(work) / "stop.txt").write_text("Stop asked at %r\n" % time.time(), "utf-8")


def minutes_of(text):
    hour, _, minute = text.strip().partition(":")
    hour, minute = int(hour), int(minute or 0)
    if not (0 <= hour <= 24 and 0 <= minute < 60):
        raise ValueError(text)
    return hour * 60 + minute


def quiet_hours(text):
    """'02:30-06:00' as minutes of the day, or None for 'none'."""
    if text.strip().lower() in ("", "none", "off"):
        return None
    try:
        start, end = text.split("-")
        return minutes_of(start), minutes_of(end)
    except ValueError:
        raise Refused("Write the pause as 02:30-06:00, or none. This was: %s" % text)


def is_quiet(hours, now):
    if not hours:
        return False
    start, end = hours
    minute = now.hour * 60 + now.minute
    return start <= minute < end if start <= end else minute >= start or minute < end


def zone(name):
    if not name:
        return None  # this computer's own
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        raise Refused("This computer does not know the time zone %s." % name)


def folder_size(folder):
    total = 0
    for path, _, names in os.walk(folder):
        for name in names:
            try:
                total += os.lstat(os.path.join(path, name)).st_size
            except OSError:
                pass
    return total


def settings(db, **changes):
    """Settings are given once and remembered in the inventory."""
    for key, value in changes.items():
        if value is not None:
            db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("setting." + key, str(value)))
    db.commit()
    found = {k[8:]: v for k, v in db.execute("SELECT key, value FROM meta WHERE key LIKE 'setting.%'")}
    return dict(DEFAULTS, **found)


class Job:
    """Use as `with Job(work, 'scan') as job:` and call job.check() all the time."""

    def __init__(self, work, doing, seconds=None, say=print, clock=None, **changes):
        self.work = Path(work)
        self.doing, self._say = doing, say
        self.changes = changes
        self.deadline = time.monotonic() + seconds if seconds else None
        self.clock = clock or (lambda: datetime.now(self.zone))
        self.progress, self.state = "", "running"
        self.asked = False
        self.told = []          # what the sorter said about working copies
        self.missed = set()     # listed folders that have work left and could not be reached
        self.uses_drive = True
        self._next = self._next_size = self._next_word = 0
        self._over = threading.Event()

    # -- start and end
    def __enter__(self):
        quiet_hours(self.changes.get("pause") or "none")
        zone(self.changes.get("timezone"))
        self.work.mkdir(parents=True, exist_ok=True)
        self._lock()
        try:
            self.db = inventory.connect(self.work, write=True)
            self.settings = settings(self.db, **self.changes)
            self.hours = quiet_hours(self.settings["pause"])
            self.zone = zone(self.settings["timezone"])
            self.limit = float(self.settings["max_gb"]) * 1e9
            self._stop_text = self._read_stop()
            self._old_signals = {}
            if threading.current_thread() is threading.main_thread():
                for name in ("SIGINT", "SIGTERM", "SIGHUP"):
                    if hasattr(signal, name):
                        number = getattr(signal, name)
                        if name == "SIGHUP" and signal.getsignal(number) == signal.SIG_IGN:
                            continue  # started with nohup, so that it goes on when the window closes
                        self._old_signals[number] = signal.signal(number, self._on_signal)
            if hasattr(os, "nice"):
                try:
                    os.nice(10)
                except OSError:
                    pass
            self._beat()
            self._thread = threading.Thread(target=self._beating, daemon=True)
            self._thread.start()
            closed.guard = closed.Guard(self.db, self.work)
        except BaseException:
            self._unlock()
            raise
        return self

    def __exit__(self, kind, error, trace):
        closed.guard = None
        try:
            if kind is None or issubclass(kind, Stopped):
                self.db.commit()
            self.db.close()
        finally:
            self._over.set()
            self._thread.join()
            self.state = "finished" if kind is None else "stopped"
            if error is not None:
                self.progress = str(error)
            try:
                self._beat()
            except OSError:
                pass
            for number, old in self._old_signals.items():
                signal.signal(number, old)
            self._unlock()

    def _lock(self):
        self._file = open(self.work / "one-at-a-time.lock", "a+")
        try:
            if os.name == "nt":
                import msvcrt
                self._file.seek(0)
                msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._file.close()
            raise Refused("organize-me is already working in this folder. Only one job runs at a time.")
        # The lock is not seen from another computer or a virtual machine, so look for signs of life too.
        other = read_json(self.work / "running.json")
        if other.get("state") in ("running", "paused") and other.get("host") != socket.gethostname() \
                and time.time() - other.get("beat", 0) < STALE:
            self._unlock()
            raise Refused("organize-me is working in this folder from %s. Only one job runs at a time." % other.get("host"))

    def _unlock(self):
        if os.name == "nt" and not self._file.closed:
            import msvcrt
            self._file.seek(0)
            try:
                msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        self._file.close()

    def _on_signal(self, *_):
        self.asked = True

    def _read_stop(self):
        try:
            return (self.work / "stop.txt").read_text("utf-8")
        except OSError:
            return ""

    def say(self, text):
        self.progress = text
        self._say(text)

    # -- signs of life, from a second thread because one slow read can take minutes
    def _beat(self):
        text = json.dumps({"doing": self.doing, "state": self.state, "progress": self.progress, "beat": time.time(),
                           "host": socket.gethostname(), "pid": os.getpid()})
        (self.work / "running.json").write_text(text + "\n", "utf-8")

    def _beating(self):
        while not self._over.wait(10):
            try:
                self._beat()
            except OSError:
                pass

    # -- the rules
    def check(self, progress=None):
        """Cheap enough to call for every file. Saves often; raises Stopped when it is time to stop."""
        if progress is not None:
            self.progress = progress
        now = time.monotonic()
        if self.asked:
            raise Stopped("Stopped as asked.")
        if now < self._next:
            return
        self._next = now + 1
        self.db.commit()
        self._must_stop(now)
        if now >= self._next_size:
            self._next_size = now + 15
            if folder_size(self.work) > self.limit * 0.95:
                raise Stopped("The work folder is close to its limit of %s GB." % self.settings["max_gb"])
            if shutil.disk_usage(self.work).free < 200e6:
                raise Stopped("The disk with the work folder is nearly full.")
        if now >= self._next_word and self.progress:
            if self._next_word:
                self._say(self.progress)
            self._next_word = now + 30
        if self.uses_drive and is_quiet(self.hours, self.clock()):
            self._wait_out_quiet_hours()

    def _must_stop(self, now):
        if self.asked or self._read_stop() != self._stop_text:
            raise Stopped("Stopped as asked.")
        if self.deadline and now >= self.deadline:
            raise Stopped("Stopped because its time was up.")

    def _until(self):
        now, end = self.clock(), self.hours[1]
        left = (end - now.hour * 60 - now.minute) % (24 * 60)
        return ("Paused for the quiet hours, %s. It is waiting and not stuck: it goes on by itself at %02d:%02d, in about %s. To go on now, use `stop` and give the command again with `--pause none`, "
                "if no backup uses the drive. That is remembered, so set the hours again afterwards." % (self.settings["pause"], end // 60, end % 60, "%d hours %d minutes" % divmod(left, 60) if left >= 120 else "%d minutes" % left))

    def _wait_out_quiet_hours(self):
        self.state = "paused"
        listed = self.progress
        self.say(self._until())
        self._beat()
        told = time.monotonic()
        while is_quiet(self.hours, self.clock()):
            self._must_stop(time.monotonic())
            if time.monotonic() - told >= TELL_AGAIN:
                told = time.monotonic()
                self.say(self._until())
            time.sleep(1)
        self.state = "running"
        self._say("Going on after the quiet hours.")
        self.progress = listed
        self._beat()
