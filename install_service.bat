@echo off
setlocal
cd /d %~dp0

set "APP_DIR="
if exist "%~dp0RTKServer.exe" set "APP_DIR=%~dp0"
if not defined APP_DIR if exist "%~dp0dist\RTKServer\RTKServer.exe" set "APP_DIR=%~dp0dist\RTKServer\"
if not defined APP_DIR set "APP_DIR=%~dp0dist\RTKServer\"

echo This script is a placeholder for future Windows service registration.
echo.
echo Current MVP recommendation:
echo 1. Build the onedir package with build_exe.bat
echo 2. Deploy the whole RTKServer directory to the IPC
echo 3. Run RTKServer manually or use a scheduled task / NSSM later
echo.
echo Suggested NSSM example:
echo   nssm install RTKServer "%APP_DIR%RTKServer.exe"
echo   nssm set RTKServer AppDirectory "%APP_DIR%"
echo   nssm set RTKServer AppStdout "%APP_DIR%logs\service.out.log"
echo   nssm set RTKServer AppStderr "%APP_DIR%logs\service.err.log"
echo.
echo No service was installed by this script.

endlocal
