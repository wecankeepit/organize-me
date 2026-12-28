@echo off
rem Runs Python with whatever comes after this file's name: with-python.cmd -m organize_me status
rem A usual installation for one person is on no path, so the usual places are looked into too, the newest version first.
rem Ends with code 9009 when there is none.
setlocal DisableDelayedExpansion
set "CHECK=import sys; sys.exit(sys.version_info < (3, 9))"
set "FOUND="
py -3 -c "%CHECK%" >nul 2>nul <nul
if "%errorlevel%"=="0" goto launcher
python -c "%CHECK%" >nul 2>nul <nul
if "%errorlevel%"=="0" set "FOUND=python"
if defined FOUND goto run
for /l %%v in (40,-1,9) do (
  for %%p in ("%LOCALAPPDATA%\Programs\Python" "%ProgramFiles%") do (
    for %%n in (Python3%%v Python3%%v-arm64 Python3%%v-32) do call :try "%%~p\%%n\python.exe"
  )
)
if defined FOUND goto run
for /l %%v in (40,-1,9) do (
  for /f "delims=" %%d in ('dir /b /ad "%APPDATA%\uv\python\cpython-3.%%v.*" 2^>nul') do call :try "%APPDATA%\uv\python\%%d\python.exe"
)
if defined FOUND goto run
echo organize-me couldn't find Python 3.9 or newer. 1>&2
echo Ask Claude: "Please install Python for organize-me." Then start this again. 1>&2
exit /b 9009

:launcher
py -3 %*
exit /b %errorlevel%

:run
"%FOUND%" %*
exit /b %errorlevel%

:try
if defined FOUND exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "%CHECK%" >nul 2>nul <nul
if "%errorlevel%"=="0" set "FOUND=%~1"
exit /b 0
