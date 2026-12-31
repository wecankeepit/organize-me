# Phones on the maps

A phone joins as one more computer, through the [plain list](../LISTS.md) that every other source uses: names, folders, sizes and dates. Nothing on it is opened, copied off or changed. The steps for Claude are in [steps.md](steps.md), "Phones". The code is `organize_me/phones.py` and, for an iPhone, `organize_me/iphone.py`.

**State, 30 December 2026: tried on invented phones only.** What is said below about real ones comes from the sources at the end and from how open programs for the same cable work.

## What a computer can list over the cable

| | Mac | Windows | Linux |
|---|---|---|---|
| **iPhone, iPad** | Yes, nothing to install | Yes, with Apple Devices from the Microsoft Store (or iTunes) | Yes, with `usbmuxd`, which many desktops have |
| **Android** | Only with Google's `adb` | Yes, through Windows' own view of the phone; better with `adb` | Yes, through the folder that a GNOME desktop shows; better with `adb` |

| | Seen | Not seen |
|---|---|---|
| **iPhone, iPad** | Photos and videos on the phone, books, recordings that lie in the shared part, and the documents of apps that share them with a computer | Messages, mail, notes, health, most apps' files, the Files app's own "On My iPhone" folders of other apps. Photos that are only in iCloud: their number, not their files |
| **Android** | Everything in shared storage: camera, downloads, documents, WhatsApp's pictures, and the memory card | What apps keep inside, such as messages. Photos that are only in Google Photos |

The room that all of this takes is on the maps as "In use, but not listed here", and **Which folders these maps cover** names it for each phone.

## Photos that are only in the cloud
- **iCloud.** With "Optimize iPhone Storage" the phone sends originals to iCloud and keeps small pictures. The cable shows only what is on the phone. organize-me counts the folders of small pictures that have no original beside them, by names alone, and says "About 340 photos and videos, only in iCloud".
  That the phone shows these folders is known from open programs, and that the count is right has not been checked on a real phone. To get the files on the maps, list a computer that has them, or set the phone to "Download and Keep Originals", which needs the room and can take days.
- **Google Photos.** "Free up space" removes photos from the phone, and nothing on the phone tells how many. Since 31 March 2025 Google lets no program list a person's whole library. The way left is Google Takeout, a download that the person asks for.

## Other ways in, and what they cost
| Way | What the person does | Why it is not the first choice |
|---|---|---|
| Cable, iPhone | Plugs it in, unlocks it, taps Trust, enters the passcode. About a minute, once for each computer | It is |
| Cable, Android with `adb` | Turns on developer options and USB debugging, taps Allow. `adb` is a small download from Google, with its own licence. A few minutes, once | It is on a Mac. Exact, quick, and names what it couldn't read. Suggest turning USB debugging off again afterwards |
| Cable, Android without `adb` | Unlocks it, chooses File transfer in the notification, each time | First choice on Windows and Linux: nothing to install. It is slow with many thousands of files |
| A backup of an iPhone on the computer | Makes one: up to hours, and as much room as the phone's files take | It leaves out photos that are in iCloud, it is full of messages and other private things, and with a password even its list of files is locked. organize-me keeps such backups closed |
| Memory card in a card reader | Takes it out of the phone | Good for a card alone: it is then an ordinary drive |
| Phone's cloud drive | Nothing | A Google Drive joins as it did before. It holds what was put there, not the phone |

## How copies are told
Files on a phone can't be opened, so copies go by what the phone says. Same name, size and date: a copy. Same name and exact size with another date, as photos often get when they are copied: a likely copy, if one single file on the computers fits. A photo counts as being on two drives when it is on the phone and on a computer.
No backup is ever suggested *onto* a phone.

Not found: photos that were changed on the way, such as HEIC turned into JPEG on Windows ("Keep Originals" in the phone's Photos settings prevents that), and those that Apple's Photos library keeps under names of its own.

## Kept safe
- The code for the iPhone can send three requests about files: list a folder, ask about a file, ask about the room. There is none in it for opening, writing or deleting. It doesn't ask for trust itself: the phone and Apple's own service do.
- For Android it runs only `ls`, `find`, `stat` and the question for the phone's name. If `adb` wasn't running before, it is stopped at the end.
- The phone's own number is kept only as a fingerprint, to know the phone again.
- A list that breaks off, because the cable came out, is dropped, and the older one stays.

## Sources
Read on 30 December 2026: [Apple on moving photos to a computer](https://support.apple.com/en-ae/120267), [Apple on what a computer backup leaves out](https://support.apple.com/en-ae/108771), [Google on its Photos interfaces](https://developers.google.com/photos/support/updates), [Google's platform tools](https://developer.android.com/tools/releases/platform-tools),
[pymobiledevice3](https://pypi.org/project/pymobiledevice3), an open program that shows how the cable works on all three systems (none of its code is used), [where an iPhone keeps small pictures of photos that are in iCloud](https://theforensicscooter.com/2022/12/05/do-you-have-a-full-sized-assetor-just-a-thumbnail-did-optimized-iphone-storage-process-occur/), [an iPhone with iOS 26 on Linux](https://www.dedoimedo.com/computers/iphone-ios-26-linux-mount.html).
