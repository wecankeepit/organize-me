"""Keeps everything that the tests write in one folder, and removes it at the end. Import this before any temporary folder is made.

A test run that was killed can't clean up, so the next one removes what it left. A lock tells a run that is still going from one that is gone.
"""
import atexit
import os
import shutil
import signal
import sys
import tempfile
from pathlib import Path

TOP = Path(tempfile.gettempdir()) / "organize-me-tests"


def _hold(path):
    """The open, locked file, or None when another run holds it."""
    file = open(path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return file
    except OSError:
        file.close()
        return None


def _remove(folder):
    """The files of a run that is gone, and its lock."""
    held = _hold(folder.with_suffix(".lock"))
    if held:
        shutil.rmtree(folder, ignore_errors=True)
        held.close()
        if not folder.exists():
            folder.with_suffix(".lock").unlink(missing_ok=True)


def start(top=TOP):
    top.mkdir(parents=True, exist_ok=True)
    for old in top.iterdir():
        if old.is_dir() and not old.is_symlink():
            _remove(old)
    # The lock comes first: a folder without one looks like that of a run that is gone, and another run that starts now would remove it.
    number, lock = tempfile.mkstemp(prefix="run-", suffix=".lock", dir=top)
    os.close(number)
    held = _hold(lock)
    folder = Path(lock).with_suffix("")
    folder.mkdir(mode=0o700)

    def end():
        if held and not held.closed:
            held.close()
            _remove(folder)

    return folder, end


if __name__ != "__main__":
    HERE, _end = start()
    atexit.register(_end)
    tempfile.tempdir = str(HERE)
    os.environ.update(TMPDIR=str(HERE), TEMP=str(HERE), TMP=str(HERE))      # for the programs that tests start
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):      # end in order, so that the line above cleans up
        if hasattr(signal, name) and signal.getsignal(getattr(signal, name)) == signal.SIG_DFL:
            signal.signal(getattr(signal, name), lambda number, _: sys.exit(128 + number))
