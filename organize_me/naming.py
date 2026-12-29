"""What a name alone says about a file. Nothing here opens a file."""
import re

KINDS = {
    "photo": "jpg jpeg jpe heic heif png gif bmp tif tiff webp raw cr2 cr3 nef arw dng orf rw2 raf srw pef avif",
    "video": "mp4 m4v mov avi mkv wmv flv mpg mpeg mts m2ts 3gp webm vob dv ogv rm rmvb divx",
    "audio": "mp3 m4a m4b m4p aac wav aif aiff flac ogg oga opus wma amr caf mid midi ape",
    "document": "doc docx docm dot dotx odt rtf txt md pages wpd wps tex pdf ps xps djvu gdoc",
    "sheet": "xls xlsx xlsm xlsb ods numbers csv tsv qif ofx qbw tax gsheet",
    "slides": "ppt pptx pps ppsx odp key gslides",
    "design": "psd psb ai eps indd indt svg xcf sketch fig afdesign afphoto afpub cdr dwg dxf skp blend gdraw "
              "stl obj 3mf step stp prproj aep fcpxml imovieproj band logicx als flp aup aup3 lrcat",
    "ebook": "epub mobi azw azw3 azw4 fb2 lit cbr cbz ibooks",
    "email": "eml emlx msg mbox pst ost olm dbx mbx",
    "contacts": "vcf ics vcs abbu",
    "code": "py js mjs cjs ts tsx jsx java c h cc cpp hpp cs go rs rb php pl pm sh bash zsh bat ps1 swift m mm kt "
            "scala r rmd jl lua sql ipynb vue svelte asm f f90 pas vb vbs lisp clj ex exs erl hs dart as fla coffee",
    "web": "html htm xhtml css scss sass less webarchive mht mhtml url webloc",
    "data": "json jsonl xml yaml yml toml ini cfg conf plist db sqlite sqlite3 mdb accdb dbf sav dta parquet h5 "
            "hdf5 mat rdata rds npy npz pkl gpx kml kmz fit tcx shp geojson log srt vtt",
    "archive": "zip rar 7z tar gz tgz bz2 tbz xz lz lzma zst sit sitx hqx cab z ace arj",
    "disk-image": "iso img bin cue nrg vhd vhdx vmdk vdi qcow2 sparseimage sparsebundle toast wim gho",
    "installer": "exe msi dmg pkg mpkg deb rpm apk ipa appx msix appimage crx xpi jar",
    "program": "dll so dylib sys ocx drv o a lib class pyc pyo pyd node wasm com scr cpl kext nib mo pak",
    "font": "ttf otf ttc woff woff2 eot pfb pfm fon dfont",
}
KIND_OF = {ext: kind for kind, exts in KINDS.items() for ext in exts.split()}

# Folders that a person sees as one thing. The value says what that thing is.
BUNDLES = {
    "app": "program", "framework": "program", "bundle": "program", "plugin": "program", "kext": "program",
    "photoslibrary": "photo", "photolibrary": "photo", "aplibrary": "photo", "lrdata": "photo",
    "imovielibrary": "video", "fcpbundle": "video", "rcproject": "video", "imovieproject": "video", "tvlibrary": "video",
    "musiclibrary": "audio", "band": "design", "logicx": "design", "rtfd": "document",
    "pages": "document", "numbers": "sheet", "key": "slides", "scriv": "document", "xcodeproj": "code",
    "sparsebundle": "disk-image", "backupbundle": "disk-image", "download": "archive", "dtbase2": "data",
}
BUNDLE_NAMES = {"iphoto library": "photo", "photo booth library": "photo", ".git": "code"}

# Dust that a computer leaves beside a person's files.
DUST = {".ds_store", "thumbs.db", "ehthumbs.db", "desktop.ini", ".localized", "icon\r", ".apdisk",
        ".volumeicon.icns", ".com.apple.timemachine.donotpresent", ".directory", "folder.jpg.tmp"}

_SECRET_DIRS = {
    ".ssh": "keys", ".gnupg": "keys", ".aws": "keys", ".azure": "keys", ".kube": "keys", ".docker": "keys",
    "keychains": "password store", ".password-store": "password store", "1password": "password store",
    "bitwarden": "password store", "keepass": "password store", "lastpass": "password store",
    "credentials": "password store",
    "firefox": "browser profile", "thunderbird": "mail database", "cookies": "browser profile",
}
_SECRET_PATHS = (  # endings of a lowercase folder path
    ("google/chrome", "browser profile"), ("google/chrome/user data", "browser profile"),
    ("chromium", "browser profile"), ("bravesoftware", "browser profile"), ("microsoft/edge", "browser profile"),
    ("microsoft edge", "browser profile"), ("mozilla", "browser profile"), (".mozilla", "browser profile"),
    ("library/safari", "browser profile"), ("library/mail", "mail database"),
    ("library/messages", "message database"), ("microsoft/outlook", "mail database"),
    ("mobilesync/backup", "phone backup"), ("mobilesync", "phone backup"),
)
_SECRET_EXT = {
    "kdbx": "password store", "kdb": "password store", "1pif": "password store", "agilekeychain": "password store",
    "opvault": "password store", "1pux": "password store", "keychain": "password store", "keychain-db": "password store",
    "psafe3": "password store", "pem": "key", "ppk": "key", "p12": "key", "pfx": "key", "gpg": "key", "asc": "key",
    "jks": "key", "ovpn": "key", "wallet": "key", "pst": "mail database", "ost": "mail database",
    "olm": "mail database", "mbox": "mail database", "dbx": "mail database", "mbx": "mail database",
}
_SECRET_EXT.update({ext: why for why, exts in {
    "saved login": "rdp rdg vnc remmina nmconnection pcf mobileconfig tblk udl ncx regsrvr ftpconfig duck htpasswd",
    "key": "crt cer der p7b p7c p8 pk8 jceks keystore bks keytab pgp skr pkr mobileprovision provisionprofile",
    "password store": "enpassdb walletx dashlane psafe pwsafe",
    "cookies": "binarycookies", "licence key": "lic",
}.items() for ext in exts.split()})
_SECRET_NAME = re.compile(
    r"^(id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|authorized_keys|known_hosts|\.env(\..+)?|\.netrc|_netrc|\.pgpass|\.npmrc|"
    r"\.pypirc|\.git-credentials|\.htpasswd|wallet\.dat|key[34]\.db|logins\.json|login data|cookies(\.sqlite)?|"
    r"credentials(\.json)?|client_secret.*\.json|service[-_]?account.*\.json)$")
_SECRET_NAMES = (          # whole names, in small letters
    ("cookies", re.compile(r"^((chrome|firefox|edge|safari|opera|brave|browser|exported|[a-z0-9-]+\.(com|org|net))[._ -])?cookies?([._ -]?(export|backup|old|\d+|\(\d+\)|[a-z0-9-]+\.(com|org|net)))*"
                           r"\.(txt|json|sqlite|db|csv|dat|xml)(-(journal|wal|shm))?$|^[^@\s]+@[^@]+\[\d+\]\.txt$|^cookies-(journal|wal|shm)$")),
    ("saved login", re.compile(r"^(sitemanager|recentservers|filezilla|confcons)\.xml$|^(winscp|ws_ftp)\.ini$|^\.?s?ftp(-config)?\.json$|^\.?ftpconfig$|^\.?(my|mylogin)\.cnf$|^pgpass\.conf$|"
                               r"^(credentials-config|data-sources)\.json$|^datasources\.local\.xml$|^wg\d+\.conf$|^rclone\.conf$|^\.(s3cfg|boto|dockercfg|vault-token)$|^kubeconfig(\..+)?$")),
    ("password store", re.compile(r"^(bitwarden|lastpass|1password|dashlane|keepass|keepassxc|nordpass|roboform|enpass|keeper|protonpass|proton pass)[ _-].*\.(csv|json|xml|txt|html?|zip|pdf)$|"
                                  r"^(logins|credentials|secrets?|token)\.(csv|json|txt|ya?ml|toml|ini|xlsx?)$")),
    ("wallet", re.compile(r"^utc--\d{4}-.*--[0-9a-f]{40}|^(electrum|multibit|metamask|exodus).*\.(json|dat|backup|txt|csv|seco)$|^wallet[._ -].*(backup|\.dat|\.json|\.aes)")),
)
_SECRET_WORD = re.compile(r"(?<![a-z])(backup[ _-]?codes?|emergency[ _-]?kit|(two|2)[ _-]?factor|authenticator[ _-]?(export|backup|codes?)|mnemonic|seed[ _-]?words?|"
                          r"(licen[cs]e|product|activation|registration)[ _-]?(keys?|codes?)|serial[ _-]?numbers?|passwords?|passwd|passcodes?|pass ?phrases?|recovery[ _-]?(codes?|keys?)|"
                          r"seed[ _-]?phrase|private[ _-]?key|2fa)(?![a-z])")


SMALLEST_SLIDES = 10000         # bytes. Even an empty Keynote presentation holds pictures


def extension(name):
    """Lowercase ending without its dot, or '' when there is none that means anything."""
    stem, dot, end = name.rpartition(".")
    if not dot or not stem.strip(".") or not end or len(end) > 14 or " " in end:
        return ""
    return end.lower()


def kind_of(name):
    return KIND_OF.get(extension(name), "other")


def is_sidecar(name):
    """A '._name' file: what a Mac writes on exFAT and network drives to hold extra details of 'name'."""
    return name.startswith("._")


def is_dust(name):
    return name.lower() in DUST or is_sidecar(name)


def bundle_kind(dir_name):
    """What a folder is, if people see it as one item, else None."""
    low = dir_name.lower()
    return BUNDLE_NAMES.get(low) or BUNDLES.get(extension(dir_name))


def secret_dir(path):
    """Why the contents of the folder at this path must not be opened, or None."""
    low = path.lower().replace("\\", "/").strip("/")
    name = low.rpartition("/")[2]
    why = _SECRET_DIRS.get(name)
    if why:
        return why
    if extension(name) in ("agilekeychain", "opvault"):
        return "password store"
    for end, reason in _SECRET_PATHS:
        if low == end or low.endswith("/" + end):
            return reason
    return None


def secret_file(name, size=None):
    """Why the file with this name must not be opened, or None. The size tells a small key file from a Keynote presentation, which has the same ending."""
    low = name.lower()
    if low.startswith("._"):
        low = low[2:]
    why = _SECRET_EXT.get(extension(low))
    if why:
        return why
    if _SECRET_NAME.match(low):
        return "key"
    for why, pattern in _SECRET_NAMES:
        if pattern.match(low):
            return why
    if extension(low) == "key" and size is not None and size < SMALLEST_SLIDES and not is_sidecar(name):
        return "key"
    if _SECRET_WORD.search(low) and kind_of(low) not in ("code", "web", "program", "photo", "video", "audio"):
        return "passwords"
    return None
