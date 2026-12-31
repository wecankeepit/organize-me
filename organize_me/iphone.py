"""An iPhone or iPad on the cable: its name, its room, and the names, sizes and dates of the files that it shows.

It speaks to the service that Apple's own programs use for the cable. A Mac has it built in, Windows gets it with Apple Devices or iTunes, and on Linux it is called
usbmuxd. The phone shows its photos and videos, books, recordings, and the documents of apps that share theirs. It asks first whether to trust the computer.

Only these requests are ever sent: list a folder, ask about a file, ask about the room. Nothing here can open, change or delete a file on the phone.
"""
import os
import plistlib
import re
import socket
import ssl
import struct
import sys
import tempfile

LOCKDOWN = 62078        # the port on the phone that says who it is and starts the other services
AFC = b"CFA6LPAA"
STATUS, READ_DIR, FILE_INFO, DEVICE_INFO = 1, 3, 10, 11
NOT_FOUND = 8
WAIT = 30
APPS = "Documents of apps"
SMALL_PICTURES = "/PhotoData/Thumbnails/V2"
PHOTOS = ("/DCIM", "/PhotoData/CPLAssets")          # taken here, and brought here by iCloud from other devices
OWN = "Apart from the photos in it, the phone's own working files, such as small versions of photos"
SYNCED = "Music and other things that a computer put there"
NOT_LISTED = {"/PhotoData": OWN, "/iTunes_Control": SYNCED}
UNLOCK = "Unlock the phone and keep it unlocked."
TRUST = "Unlock the phone, tap Trust when it asks about this computer, and enter its passcode."


class Silent(Exception):
    """The phone or the service for the cable doesn't answer, or says no. The text says what the person can do."""


# ---------- the service for the cable ----------


def _address():
    named = os.environ.get("USBMUXD_SOCKET_ADDRESS")            # the usual way to name another one
    if named:
        host, colon, port = named.rpartition(":")
        return (host, int(port)) if colon and port.isdigit() else re.sub("^UNIX:", "", named)
    return ("127.0.0.1", 27015) if sys.platform == "win32" else "/var/run/usbmuxd"


def _exactly(sock, count):
    parts = []
    while count:
        part = sock.recv(min(count, 1 << 20))
        if not part:
            raise Silent("The phone stopped answering. Check the cable and try again.")
        parts.append(part)
        count -= len(part)
    return b"".join(parts)


class _Service:
    def __init__(self):
        where = _address()
        self.sock = socket.create_connection(where, WAIT) if isinstance(where, tuple) else socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(WAIT)
        if not isinstance(where, tuple):
            try:
                self.sock.connect(where)
            except OSError:
                self.sock.close()
                raise

    def ask(self, **what):
        body = plistlib.dumps(dict(what, ClientVersionString="organize-me", ProgName="organize-me", kLibUSBMuxVersion=3))
        self.sock.sendall(struct.pack("<IIII", 16 + len(body), 1, 8, 1) + body)
        size = struct.unpack("<I", _exactly(self.sock, 4))[0]
        return plistlib.loads(_exactly(self.sock, size - 4)[12:])


def _once(**what):
    service = _Service()
    try:
        return service.ask(**what)
    finally:
        service.sock.close()


def attached():
    """[(number on the cable, the phone's own number)], or None when this computer has no service for iPhones."""
    try:
        said = _once(MessageType="ListDevices")
    except (OSError, Silent, plistlib.InvalidFileException):
        return None
    some = [d.get("Properties", {}) for d in said.get("DeviceList", [])]
    return [(d["DeviceID"], d["SerialNumber"]) for d in some if d.get("ConnectionType") == "USB"]


# ---------- one phone ----------


class Phone:
    """One phone on the cable. `with Phone(number, serial) as phone`; its name is known at once, the rest after `open`."""

    def __init__(self, number, serial):
        self.number, self.serial = number, serial
        self.keys, self.lockdown, self.sockets = None, None, []

    def __enter__(self):
        try:
            self.lockdown = self._connect(LOCKDOWN)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        for sock in self.sockets:
            sock.close()

    def _connect(self, port):
        service = _Service()
        self.sockets.append(service.sock)
        if service.ask(MessageType="Connect", DeviceID=self.number, PortNumber=socket.htons(port)).get("Number") != 0:
            raise Silent("The phone doesn't answer. Unplug it, plug it in again and unlock it.")
        return service.sock

    @staticmethod
    def _plist(sock, what):
        body = plistlib.dumps(what)
        sock.sendall(struct.pack(">I", len(body)) + body)
        return Phone._answer(sock)

    @staticmethod
    def _answer(sock):
        return plistlib.loads(_exactly(sock, struct.unpack(">I", _exactly(sock, 4))[0]))

    def _ask(self, request, **more):
        said = self._plist(self.lockdown, dict(more, Label="organize-me", Request=request))
        if said.get("Error"):
            raise Silent(UNLOCK if said["Error"] in ("PasswordProtected", "PasscodeRequired") else TRUST if said["Error"] in ("InvalidHostID", "InvalidConnection", "UserDeniedPairing", "PairingDialogResponsePending")
                         else "The phone said no: %s." % said["Error"])
        return said

    def name(self):
        return self._ask("GetValue", Key="DeviceName").get("Value") or "iPhone"

    def model(self):
        """Such as "iPhone17,3"."""
        return self._ask("GetValue", Key="ProductType").get("Value") or ""

    def _private(self, sock):
        """The same connection, encrypted with the keys that this computer and the phone agreed on when the person tapped Trust. The phone's certificate is made by itself, so there is nobody to check it with."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        if ssl.OPENSSL_VERSION.startswith("OpenSSL"):
            context.set_ciphers("ALL:!aNULL:!eNULL:@SECLEVEL=0")         # these certificates are older in style than OpenSSL likes
        file, path = tempfile.mkstemp()         # only this user can read it, and only for this moment. Python takes keys from files alone.
        try:
            with os.fdopen(file, "wb") as out:
                out.write(self.keys["HostCertificate"].rstrip() + b"\n" + self.keys["HostPrivateKey"])
            context.load_cert_chain(path)
        finally:
            os.remove(path)
        sock = context.wrap_socket(sock)
        self.sockets.append(sock)
        return sock

    def open(self):
        """Says that this computer is a trusted one. The phone must know it already: Apple's service asks the person, and this program never does."""
        said = _once(MessageType="ReadPairRecord", PairRecordID=self.serial).get("PairRecordData")
        if not said:
            raise Silent(TRUST)
        self.keys = plistlib.loads(said)
        try:
            if self._ask("StartSession", HostID=self.keys["HostID"], SystemBUID=self.keys["SystemBUID"]).get("EnableSessionSSL"):
                self.lockdown = self._private(self.lockdown)
        except ssl.SSLError:
            raise Silent(TRUST) from None

    def start(self, service):
        said = self._ask("StartService", Service=service)
        sock = self._connect(said["Port"])
        return self._private(sock) if said.get("EnableServiceSSL") else sock

    def files(self):
        return Files(self.start("com.apple.afc"))

    def apps(self):
        """[(name, identifier)] of the apps that let a computer see their documents."""
        sock = self.start("com.apple.mobile.installation_proxy")
        said = self._plist(sock, {"Command": "Browse", "ClientOptions": {"ApplicationType": "User", "ReturnAttributes": ["CFBundleIdentifier", "CFBundleDisplayName", "UIFileSharingEnabled"]}})
        found = []
        while True:
            found += [(a.get("CFBundleDisplayName") or a["CFBundleIdentifier"], a["CFBundleIdentifier"]) for a in said.get("CurrentList", []) if a.get("UIFileSharingEnabled")]
            if said.get("Status") == "Complete" or said.get("Error"):
                return sorted(found)
            said = self._answer(sock)

    def documents(self, app):
        """The documents of one app, or None when the phone doesn't show them."""
        sock = self.start("com.apple.mobile.house_arrest")
        return None if self._plist(sock, {"Command": "VendDocuments", "Identifier": app}).get("Error") else Files(sock)


class Files:
    """The files that the phone shows, by their place. It can list and ask, and has no way to do anything else."""

    def __init__(self, sock):
        self.sock, self.count = sock, 0

    def _ask(self, what, path=None):
        body = b"" if path is None else os.fsencode(path) + b"\0"
        self.count += 1
        self.sock.sendall(AFC + struct.pack("<QQQQ", 40 + len(body), 40 + len(body), self.count, what) + body)
        magic, size, _, _, kind = struct.unpack("<8sQQQQ", _exactly(self.sock, 40))
        if magic != AFC or size < 40:
            raise Silent("The phone gave an answer that organize-me doesn't know.")
        said = _exactly(self.sock, size - 40)
        if kind == STATUS:
            number = struct.unpack("<Q", said[:8])[0]
            if number:
                raise FileNotFoundError(path) if number == NOT_FOUND else PermissionError("The phone doesn't show it (%d)" % number)
            return []
        return [os.fsdecode(p) for p in said.split(b"\0")[:-1]]

    def names(self, folder):
        return sorted(n for n in self._ask(READ_DIR, folder) if n not in (".", "..", ""))

    def _facts(self, what, path=None):
        said = self._ask(what, path)
        return dict(zip(said[::2], said[1::2]))

    def about(self, path):
        """(is it a folder, is it a file, bytes, changed, made)"""
        f = self._facts(FILE_INFO, path)
        when = lambda key: int(f[key]) / 1e9 if int(f.get(key) or 0) > 0 else None  # noqa: E731
        return f.get("st_ifmt") == "S_IFDIR", f.get("st_ifmt") == "S_IFREG", int(f.get("st_size") or 0), when("st_mtime"), when("st_birthtime")

    def room(self):
        """(bytes in all, bytes free, bytes in a block) of the whole phone, or None"""
        f = self._facts(DEVICE_INFO)
        return (int(f["FSTotalBytes"]), int(f.get("FSFreeBytes") or 0), int(f.get("FSBlockSize") or 4096)) if int(f.get("FSTotalBytes") or 0) else None

    def walk(self, top="", shown="", leave=()):
        """('file', path, bytes, changed, made) for each file under `top`, and ('not listed', folder, why) for each folder that stays out. `leave` is {folder: why}, and `shown` stands for `top` in each path."""
        waiting = [top]
        while waiting:
            folder = waiting.pop()
            try:
                names = self.names(folder or "/")
            except (FileNotFoundError, PermissionError) as error:
                yield "not listed", shown + folder[len(top):], "Could not be read (%s)" % (error if isinstance(error, PermissionError) else "it isn't there")
                continue
            for name in names:
                path = "%s/%s" % (folder, name)
                if path in leave:
                    yield "not listed", shown + path[len(top):], leave[path]
                    continue
                try:
                    is_folder, is_file, size, changed, made = self.about(path)
                except (FileNotFoundError, PermissionError):        # gone since, or closed
                    continue
                if is_folder:
                    waiting.append(path)
                elif is_file:
                    yield "file", shown + path[len(top):], size, changed, made


def walk(phone, tell):
    """All that the phone shows, as Files.walk gives it, and ('only in iCloud', number of photos, or None when the phone doesn't let us count them)."""
    files, here = phone.files(), set()
    for top in ("", PHOTOS[1]):
        for found in files.walk(top, top, NOT_LISTED if not top else {}):
            if found[1] == top and top:             # a phone without iCloud Photos has no such folder
                continue
            if found[0] == "file" and found[1].startswith(PHOTOS):
                here.add(found[1])
            yield found
    tell("Counting the photos that are only in iCloud")
    yield "only in iCloud", _only_in_cloud(files, here)
    for name, app in phone.apps():
        documents = phone.documents(app)
        if documents:
            yield from documents.walk("/Documents", "/%s/%s" % (APPS, re.sub(r"[/\x00-\x1f]", "_", name)))


def _only_in_cloud(files, here):
    """
    How many photos have a small picture on the phone and no file. With "Optimize iPhone Storage" the originals are only in iCloud, and the phone keeps a folder for each,
    under the original's place and name, with its small pictures. Only the names of these folders are asked for.
    """
    count = None
    for top in PHOTOS:
        try:
            folders = files.names(SMALL_PICTURES + top)
            count = count or 0
            for folder in folders:
                count += sum("%s/%s/%s" % (top, folder, name) not in here for name in files.names("%s%s/%s" % (SMALL_PICTURES, top, folder)))
        except (FileNotFoundError, PermissionError):
            continue
    return count
