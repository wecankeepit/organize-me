@echo off
rem Double-click this. It shows your folders in the browser and lets you choose which ones Claude may use.
title organize-me: choose folders
cd /d "%~dp0"
if not exist "organize_me\with-python.cmd" goto unpack
call "organize_me\with-python.cmd" -m organize_me.choose
goto end
:unpack
echo Extract the ZIP file first: right-click it, choose Extract All, and start this file in the new folder.
:end
echo.
pause
