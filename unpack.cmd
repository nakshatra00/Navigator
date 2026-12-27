@echo off
cd /d "%~dp0"
echo Joining the parts...
copy /b /y part01+part02+part03+part04+part05+part06+part07+part08+part09+part10+part11 NAVigator.zip >nul || goto failed
certutil -hashfile NAVigator.zip SHA256 | findstr /i 61cb3874eb8f8c0cd4cd66fd7795eefeb69e1513b62d0e7e333e35209061c1bb >nul || goto failed
echo Extracting. This can take a minute...
"%SystemRoot%\System32\tar.exe" -xf NAVigator.zip || goto extract
echo Ready. Now run these two commands:
echo   cd NAVigator-Server-20261227-1831
echo   "1 Set up NAVigator.cmd"
exit /b 0
:failed
echo The download is not complete. Delete this folder and download it again.
exit /b 1
:extract
echo NAVigator.zip is complete but was not extracted. Right-click it and choose Extract All.
exit /b 1
