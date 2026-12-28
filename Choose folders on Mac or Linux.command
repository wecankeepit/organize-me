#!/bin/sh
# Double-click this. It shows your folders in the browser and lets you choose which ones Claude may use.
cd "$(dirname "$0")" || exit 1
if python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  python3 -m organize_me.choose
else
  echo 'Python 3.9 or newer is needed. Ask Claude: "Please install Python for organize-me." Then start this again.'
fi
printf '\nPress Enter to close. '
read -r _
