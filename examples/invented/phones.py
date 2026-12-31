"""An invented couple's laptop, iPhone and Android phone, to try phones without one.

    python3 examples/invented/phones.py private/phones        # lists the laptop and both phones, and makes the maps

The iPhone is a small server that answers as Apple's service for the cable does, with the same encryption, and writes down every request. The Android phone is a stand-in for
Google's `adb` that runs the same shell command on a folder of invented files, so it needs a Mac or Linux. No real phone has been tried with this.

Mira takes photos on the iPhone, where most originals are only in iCloud, and has copied last summer's to the laptop. Jonas has an Android phone with a memory card.
"""
import datetime
import json
import os
import plistlib
import shutil
import socket
import socketserver
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(TOP), str(Path(__file__).resolve().parent)]
from sparse import sparse  # noqa: E402

IPHONE, ANDROID, LAPTOP = "Mira's iPhone", "Jonas's Pixel", "Family laptop"
SERIAL, NUMBER = "00008130-000INVENTED0001", 7
GB = 10 ** 9
IN_CLOUD = 340


def day(number, year=2026):
    return datetime.datetime(year, 1, 1, 15, 30, tzinfo=datetime.timezone.utc).timestamp() + 86400 * number


def size_of(n, base=2100000):
    return base + n * 7919 % 900001 | 1


def iphone_files():
    """{path: (bytes, changed)} of the iPhone"""
    out = {}
    for n in range(1, 61):
        ending = "MOV" if n % 9 == 0 else "HEIC"
        out["/DCIM/%dAPPLE/IMG_%04d.%s" % (100 + n // 40, n, ending)] = size_of(n, 40000000 if ending == "MOV" else 2100000), day(150 + n)
    for n in range(12):
        out["/PhotoData/CPLAssets/group%d/5D3A%04d-0000-4000-8000-00000000INV.JPG" % (100 + n % 3, n)] = size_of(900 + n), day(20 + n)
    out["/Books/Purchases/Field notes on tidal birds.epub"] = 1812233, day(3)
    out["/Recordings/20260412 101500.m4a"] = 5120331, day(101)
    out["/iTunes_Control/Music/F00/ABCD.mp3"] = 7001233, day(1)
    out["/PhotoData/Photos.sqlite"] = 90001231, day(200)
    for path in [p for p in out if p.startswith(("/DCIM", "/PhotoData/CPLAssets"))]:
        out["/PhotoData/Thumbnails/V2%s/5005.JPG" % path] = 20011, day(200)
    for n in range(IN_CLOUD):
        out["/PhotoData/Thumbnails/V2/DCIM/%dAPPLE/IMG_%04d.HEIC/5005.JPG" % (110 + n // 100, 1000 + n)] = 20011, day(n, 2024)
    return out


APPS = {"org.example.sketchpad": ("Sketchpad", {"/Documents/Kitchen plan.pdf": (911237, day(77)), "/Documents/Garden/Beds in spring.pdf": (433211, day(80))}), "org.example.closed": ("Closed app", None)}


def android_files():
    """{(folder of the stand-in, path): (bytes, changed)} of the Android phone"""
    out = {}
    for n in range(1, 41):
        stamp = datetime.datetime.fromtimestamp(day(100 + n), datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        out["sdcard", "DCIM/Camera/PXL_%s%03d.%s" % (stamp, n, "mp4" if n % 10 == 0 else "jpg")] = size_of(2000 + n, 60000000 if n % 10 == 0 else 3100000), day(100 + n)
    for n in range(6):
        out["sdcard", "Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images/IMG-202605%02d-WA0001.jpg" % (n + 1)] = size_of(3000 + n, 150000), day(121 + n)
    out["sdcard", "Download/Rental contract Jonas.pdf"] = 221237, day(60)
    out["sdcard", "Documents/Band/Song ideas.docx"] = 41237, day(70)
    out["sdcard", "Documents/Band/two\nlines.txt"] = 1237, day(70)
    out["sdcard", "DCIM/.thumbnails/123.jpg"] = 9999, day(70)
    out["sdcard", "Android/data/org.example.game/files/level.dat"] = 5000011, day(5)
    for n in range(8):
        out["storage/1A2B-3C4D", "DCIM/100GOPRO/GOPR%04d.MP4" % (n + 1)] = size_of(4000 + n, 80000000), day(180 + n)
    return out


def laptop_files():
    """Mira's photos 1 to 30 from the iPhone: the first 20 with their dates, the others with the day when they were copied. And papers."""
    phone, out = iphone_files(), {}
    for path, (size, changed) in phone.items():
        name = path.rpartition("/")[2]
        if path.startswith("/DCIM") and int(name[4:8]) <= 30:
            out["Pictures/Summer by the sea/" + name] = size, changed if int(name[4:8]) <= 20 else day(240)
    out["Documents/Rent/Rental contract Jonas.pdf"] = 221237, day(60)
    for month in range(1, 9):
        out["Documents/Rent/Rent statement 2026-%02d.pdf" % month] = 31000 + month * 311, day(30 * month)
    return out


def write(folder, files):
    for path, (size, changed) in files.items():
        to = Path(folder, *path) if isinstance(path, tuple) else Path(folder, path)
        to.parent.mkdir(parents=True, exist_ok=True)
        mark = ("%s %d invented " % (to.name, size)).encode()
        with open(to, "wb") as out:
            sparse(out)
            out.write(mark[:size])
            out.truncate(size)
        os.utime(to, (changed, changed))


# ---------- the iPhone ----------


class Server(socketserver.ThreadingTCPServer):
    """Answers as Apple's service for the cable does. `asked` holds every request; `trusted` and `locked` can be changed; `drop_after` ends the connection after so many questions about files."""
    allow_reuse_address = daemon_threads = True

    def __init__(self, trusted=True, encrypted=True, files=None):
        super().__init__(("127.0.0.1", 0), Cable)
        self.trusted, self.locked, self.drop_after, self.asked = trusted, False, None, []
        self.files = iphone_files() if files is None else files
        self.keys = _keys() if encrypted else {"HostCertificate": b"", "HostPrivateKey": b""}
        self.encrypted = encrypted
        threading.Thread(target=self.serve_forever, daemon=True).start()
        self.address = "127.0.0.1:%d" % self.server_address[1]

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (OSError, EOFError)):
            super().handle_error(request, client_address)


def _keys():
    """A key and a certificate made for this one run."""
    with tempfile.TemporaryDirectory() as folder:
        key, cert = os.path.join(folder, "key"), os.path.join(folder, "cert")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=invented", "-days", "2", "-keyout", key, "-out", cert], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"HostCertificate": Path(cert).read_bytes(), "HostPrivateKey": Path(key).read_bytes()}


class Cable(socketserver.BaseRequestHandler):
    def exactly(self, count):
        out = b""
        while len(out) < count:
            part = self.request.recv(count - len(out))
            if not part:
                raise EOFError
            out += part
        return out

    def handle(self):
        while True:
            size, _, _, tag = struct.unpack("<IIII", self.exactly(16))
            what = plistlib.loads(self.exactly(size - 16))
            self.server.asked.append(what["MessageType"])
            answer = {"MessageType": "Result", "Number": 0}
            if what["MessageType"] == "ListDevices":
                answer = {"DeviceList": [{"DeviceID": NUMBER, "MessageType": "Attached", "Properties": {"ConnectionType": "USB", "DeviceID": NUMBER, "SerialNumber": SERIAL}}]}
            elif what["MessageType"] == "ReadPairRecord":
                answer = {"PairRecordData": plistlib.dumps(dict(self.server.keys, HostID="HOST", SystemBUID="BUID"))} if self.server.trusted else {"MessageType": "Result", "Number": 2}
            body = plistlib.dumps(answer)
            self.request.sendall(struct.pack("<IIII", 16 + len(body), 1, 8, tag) + body)
            if what["MessageType"] == "Connect":
                port = socket.ntohs(what["PortNumber"])
                return {62078: self.lockdown, 5001: self.files, 5002: self.apps, 5003: self.documents}[port]()

    def encrypt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "both")
            Path(path).write_bytes(self.server.keys["HostCertificate"] + self.server.keys["HostPrivateKey"])
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(path)
            context.load_verify_locations(path)
            context.verify_mode = ssl.CERT_REQUIRED         # the phone wants to see the computer's certificate
        self.request = context.wrap_socket(self.request, server_side=True)

    def hear(self):
        what = plistlib.loads(self.exactly(struct.unpack(">I", self.exactly(4))[0]))
        self.server.asked.append(what.get("Request") or what.get("Command"))
        return what

    def say(self, answer):
        body = plistlib.dumps(answer)
        self.request.sendall(struct.pack(">I", len(body)) + body)

    def lockdown(self):
        session = False
        while True:
            what = self.hear()
            if what["Request"] == "GetValue":
                self.say({"Value": IPHONE})
            elif what["Request"] == "StartSession":
                session = self.server.trusted and what["HostID"] == "HOST"
                self.say({"SessionID": "1", "EnableSessionSSL": self.server.encrypted} if session else {"Error": "InvalidHostID"})
                if session and self.server.encrypted:
                    self.encrypt()
            elif self.server.locked:
                self.say({"Error": "PasswordProtected"})
            elif session:
                self.say({"Port": {"com.apple.afc": 5001, "com.apple.mobile.installation_proxy": 5002, "com.apple.mobile.house_arrest": 5003}[what["Service"]], "EnableServiceSSL": self.server.encrypted})

    def apps(self):
        if self.server.encrypted:
            self.encrypt()
        self.hear()
        for app, (name, files) in APPS.items():
            self.say({"CurrentList": [dict({"CFBundleIdentifier": app, "CFBundleDisplayName": name}, **({"UIFileSharingEnabled": True} if files else {}))], "Status": "BrowsingApplications"})
        self.say({"Status": "Complete"})
        self.exactly(1)

    def documents(self):
        if self.server.encrypted:
            self.encrypt()
        app = self.hear()["Identifier"]
        self.say({"Status": "Complete"})
        self.files(APPS[app][1], False)

    def files(self, files=None, encrypt=True):
        if encrypt and self.server.encrypted:
            self.encrypt()
        files = self.server.files if files is None else files
        folders = {"/": set()}
        for path in files:
            while path != "/":
                above, _, name = path.rpartition("/")
                folders.setdefault(above or "/", set()).add(name)
                path = above or "/"
        count = 0
        while True:
            magic, size, _, number, kind = struct.unpack("<8sQQQQ", self.exactly(40))
            path = self.exactly(size - 40).rstrip(b"\0").decode()
            self.server.asked.append("files %d" % kind)
            count += 1
            if self.server.drop_after and count > self.server.drop_after:
                return
            said, answer = 2, None
            if kind == 3 and path in folders:
                answer = [".", "..", *sorted(folders[path])]
            elif kind == 10 and (path in folders or path in files):
                bytes_, changed = files.get(path, (64, day(0)))
                answer = ["st_size", str(bytes_), "st_ifmt", "S_IFREG" if path in files else "S_IFDIR", "st_mtime", str(int(changed) * GB), "st_birthtime", str(int(changed) * GB)]
            elif kind == 11:
                answer = ["Model", "invented", "FSTotalBytes", str(128 * GB), "FSFreeBytes", str(31 * GB), "FSBlockSize", "4096"]
            body = b"".join(a.encode() + b"\0" for a in answer) if answer else struct.pack("<Q", 8)
            self.request.sendall(struct.pack("<8sQQQQ", magic, 40 + len(body), 40, number, said if answer else 1) + body)


# ---------- the Android phone ----------

ADB = '''#!%(python)s
import json, os, subprocess, sys
top, what = %(top)r, sys.argv[1:]
with open(os.path.join(top, "asked.txt"), "a") as out:
    out.write(json.dumps(what) + "\\n")
if what[0] == "devices":
    state = open(os.path.join(top, "state.txt")).read().strip()
    print("List of devices attached\\nINVENTED42      %%s usb:1-1 product:shiba model:Pixel_8 device:shiba transport_id:1\\n" %% state)
elif what[0] == "-s":
    ask = what[3]
    if ask.startswith("settings"):
        print(%(name)r)
    elif ask.startswith("stat -f"):
        print("62500000 20000000 4096" if "/sdcard" in ask else "15625000 9000000 4096")
    else:
        for place in ("/sdcard", "/storage"):
            ask = ask.replace(place, top + place)
        path = os.path.join(top, "programs") + os.pathsep + os.environ["PATH"]
        done = subprocess.run(["sh", "-c", ask], env=dict(os.environ, PATH=path), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        sys.stdout.buffer.write(done.stdout.replace(top.encode(), b""))
        sys.stderr.buffer.write(done.stderr.replace(top.encode(), b""))
'''

# A phone's own `stat` takes -c, and so does Linux's, but a Mac's doesn't. So the invented phone brings its own.
STAT = '''#!%(python)s
import os, re, sys
_, option, form, *paths = sys.argv
assert option == "-c", option
for path in paths:
    about = os.lstat(path)
    said = {"s": str(about.st_size), "Y": str(int(about.st_mtime)), "n": path}
    sys.stdout.buffer.write(os.fsencode(re.sub("%%(.)", lambda m: said[m[1]], form)) + b"\\n")
'''


def android(folder, work):
    """Writes the phone's files into `folder`, and the stand-in for `adb` where a real one would be unpacked."""
    folder = Path(folder).resolve()
    write(folder, android_files())
    (folder / "state.txt").write_text("device")
    for program, text in ((Path(work) / "platform-tools" / "adb", ADB), (folder / "programs" / "stat", STAT)):
        program.parent.mkdir(parents=True, exist_ok=True)
        program.write_text(text % {"python": sys.executable, "top": str(folder), "name": ANDROID})
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
    return folder


def main(work):
    from organize_me import __main__ as program
    work = Path(work)
    if work.exists() and any(work.iterdir()):
        raise SystemExit("%s is not empty, so nothing was written." % work)
    with tempfile.TemporaryDirectory() as folder:
        write(Path(folder, "laptop"), laptop_files())
        android(Path(folder, "phone"), work)
        server = Server(encrypted=bool(shutil.which("openssl")))
        os.environ["USBMUXD_SOCKET_ADDRESS"] = server.address
        for command in (["run", str(Path(folder, "laptop", "Documents")), str(Path(folder, "laptop", "Pictures")), "--pause", "none", "--computer", LAPTOP], ["phone"], ["covered"],
                        ["maps", "--title", "Example: an invented couple's laptop and phones", "--invented"]):
            code = program.main([*command, "--work", str(work)])
            if code:
                raise SystemExit(code)
    print("Asked of the iPhone: %s" % json.dumps(sorted(set(server.asked))))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
