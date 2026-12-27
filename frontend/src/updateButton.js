// A small Windows file for a PC that has internet and can open this site. Double-clicked, it downloads the files
// the server lists from AMFI and uploads them to the server. Browsers cannot do this: AMFI does not let other sites read its files.
// It uses only Command Prompt and the curl that comes with Windows, because office PCs may block PowerShell.
export const isLocal = hostname => ['localhost', '127.0.0.1', '[::1]'].includes(hostname)

const SETTINGS = String.raw`"HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings"`

export function updateButton(origin) {
  if (!/^https?:\/\/[\w.:[\]-]+$/.test(origin)) throw new Error('Unexpected server address.')
  return String.raw`@echo off
setlocal
title Update NAVigator
set "SERVER=${origin}"
set "CURL=%SystemRoot%\System32\curl.exe"
set "DIR=%TEMP%\navigator-%RANDOM%%RANDOM%"
if not exist "%CURL%" echo Not updated: this PC has no curl. Use the links and the upload box on the Data Update page.& goto end
mkdir "%DIR%" || goto end
rem AMFI may be behind the office proxy; the server is not.
set "PROXY="
for /f "tokens=3" %%a in ('reg query ${SETTINGS} /v ProxyEnable 2^>nul ^| find "0x1"') do for /f "tokens=3" %%b in ('reg query ${SETTINGS} /v ProxyServer 2^>nul ^| find "REG_SZ"') do set "PROXY=--proxy %%b"
"%CURL%" --noproxy * -sS -f -o "%DIR%\list" "%SERVER%/api/updates/files" || goto noserver
set N=0
set "NAMES="
set "BAD="
type nul > "%DIR%\all"
for /f "usebackq tokens=1,*" %%k in ("%DIR%\list") do if not defined BAD call :get %%k "%%l"
if defined BAD echo Not updated: a file could not be downloaded from AMFI. Try again later.& goto clean
echo Updating the server. This can take a few minutes...
for /f tokens^=4^ delims^=^" %%t in ('%CURL% --noproxy * -sS "%SERVER%/api/security-token"') do set "TOKEN=%%t"
"%CURL%" --noproxy * -sS -X POST -H "X-Navdb-Token: %TOKEN%" -H "X-Files: [%NAMES:~1%]" -H "Content-Type: application/octet-stream" -H "Accept: text/plain" --data-binary "@%DIR%\all" "%SERVER%/api/updates/upload" || goto noserver
goto clean
:noserver
echo Not updated: the server did not answer. Check that NAVigator is running at %SERVER%
:clean
rmdir /s /q "%DIR%"
:end
pause
exit /b
:get
set /a N+=1
echo Downloading %1 file %N% from AMFI...
"%CURL%" %PROXY% -sS -f --retry 2 --max-time 300 -o "%DIR%\%N%" %2 || set BAD=1
if defined BAD exit /b
for %%s in ("%DIR%\%N%") do set "NAMES=%NAMES%,[\"%1 file %N%\",%%~zs]"
copy /b "%DIR%\all"+"%DIR%\%N%" "%DIR%\all" >nul || set BAD=1
ping -n 4 127.0.0.1 >nul
exit /b
`.replace(/\n/g, '\r\n')
}
