"""Saved logins, keys, cookies and wallets, known by their first bytes. naming.py knows most of them by name, so that they are never opened at all.

The rest have a name that says nothing. The guard reads the first 4 KB before any step gets such a file, and closes it for good if they tell its kind.
"""
import re

HEAD = 4096
LOGIN, KEY, COOKIES, PASSWORDS, WALLET, CODES, LICENCE = "saved login", "key", "cookies", "password store", "wallet", "recovery codes", "licence key"

_BYTES = ((b"\x03\xd9\xa2\x9a", PASSWORDS), (b"cook\x00", COOKIES), (b"opdata01", PASSWORDS), (b"\xfe\xed\xfe\xed\x00", KEY), (b"kych\x00", PASSWORDS))       # KeePass, Safari, 1Password, Java, a Mac's keychain
_TEXT = [(re.compile(pattern, re.I | re.M), why) for pattern, why in (
    (r"^\s*-{4,5} ?BEGIN [A-Z0-9 ]*(PRIVATE KEY|CERTIFICATE|OPENVPN STATIC KEY)", KEY),
    (r"\A(PuTTY-User-Key-File-\d|SSH PRIVATE KEY FILE FORMAT)", KEY),
    (r"\A-+ ?BEGIN [A-Z0-9 ]*LICEN[CS]E", LICENCE),
    (r"\A#( Netscape)? HTTP Cookie File|\A#LWP-Cookies-", COOKIES),
    (r"\A\s*[\[{](?=[\s\S]*\"(domain|host)\")(?=[\s\S]*\"(httpOnly|sameSite|hostOnly|isHttpOnly)\")", COOKIES),
    (r"^(full address|screen mode id|password 51|gatewayhostname):[sib]:", LOGIN),
    (r"^\[Interface\][\s\S]*^PrivateKey\s*=", LOGIN),
    (r"\A(?=[\s\S]*^client\s*$)(?=[\s\S]*^remote \S+)(?=[\s\S]*^dev (tun|tap))", LOGIN),
    (r"^(enc_)?GroupPwd\s*=\s*\S|^enc_UserPassword\s*=", LOGIN),
    (r"^\[(vpn-secrets|wifi-security)\]", LOGIN),
    (r"<(FileZilla3|RDCMan|RegisteredServers:|mrng:Connections)\b|<Connections Ver=|<sshtunnels?\b", LOGIN),
    (r"^\[Sessions\\|\\Software\\(SimonTatham\\PuTTY|Martin Prikryl\\WinSCP)", LOGIN),
    (r"\A\s*\[oledb\]", LOGIN),
    (r"^\s*machine \S+\s+login \S+", LOGIN),
    (r"\A\s*\[client\][\s\S]*^password\s*=\s*\S", LOGIN),
    (r"<KeePassFile>|<pwlist>|<!DOCTYPE KEEPASSX_DATABASE>", PASSWORDS),
    (r"\A\s*\{[\s\S]*\"(login|passwordHistory)\"\s*:[\s\S]*\"password\"\s*:|\A\s*\{\s*\"encrypted\"\s*:\s*(true|false)", PASSWORDS),
    (r"\A\s*\{(?=[\s\S]*\"(wallet_type|seed_version)\")", WALLET),
    (r"\A\s*\{(?=[\s\S]*\"ciphertext\")(?=[\s\S]*\"kdf(params)?\")", WALLET),
    (r"BitLocker[^\n]{0,60}recovery key", CODES),
)]
_TABLES = ((b"moz_cookies", COOKIES), (b"CREATE TABLE cookies", COOKIES), (b"CREATE TABLE logins", PASSWORDS), (b"moz_logins", PASSWORDS))
_CODES = re.compile(r"\b(backup|recovery|verification|one-time) codes?\b", re.I)
_ONE_CODE = re.compile(r"(?<![\w-])(?=[\w-]*\d)(?:[0-9a-z]{4,6}[- ][0-9a-z]{4,6}|\d{8}|[0-9a-f]{10})(?![\w-])", re.I)
_LOGIN_NAMES = {"username", "user name", "user", "login", "login_username", "login name", "login_uri", "url", "website", "web site", "site", "account", "hostname", "host", "email"}
_PASSWORD_NAMES = {"password", "login_password", "passwort", "kennwort", "mot de passe", "contrase\u00f1a", "senha", "wachtwoord"}


def _text(head):
    for mark, code in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"), (b"\xef\xbb\xbf", "utf-8")):
        if head.startswith(mark):
            return head[len(mark):].decode(code, "replace")
    return "" if b"\0" in head else head.decode("utf-8", "replace")


def tells(head, ext=""):
    """Why a file that begins with these bytes must stay closed, or None."""
    for sign, why in _BYTES:
        if head.startswith(sign):
            return why
    if head.startswith(b"SQLite format 3\0"):
        return next((why for sign, why in _TABLES if sign in head), None)
    if ext == "key" and not head.startswith(b"PK"):          # a Keynote presentation is a zip
        return KEY
    text = _text(head)
    if not text:
        return None
    for sign, why in _TEXT:
        if sign.search(text):
            return why
    first = {c.strip(" \"'\r").lower() for c in re.split(r"[,;\t]", text.lstrip().partition("\n")[0])}
    if first & _PASSWORD_NAMES and first & _LOGIN_NAMES:
        return PASSWORDS
    if _CODES.search(text) and len(_ONE_CODE.findall(text)) >= 5:
        return CODES
    return None
