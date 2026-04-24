@echo off
setlocal
cd /d %~dp0

if not exist .venv (
  py -3.11 -m venv .venv 2>nul
  if errorlevel 1 (
    python -m venv .venv
  )
)

call .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Dependency installation failed. Please verify Python, pip, network access, and retry.
  exit /b 1
)

if exist build rmdir /s /q build
if exist dist\RTKServer rmdir /s /q dist\RTKServer

pyinstaller --noconfirm --clean RTKServer.spec
if errorlevel 1 (
  echo.
  echo PyInstaller build failed. Please inspect the output above and logs before retrying.
  exit /b 1
)

if not exist dist\RTKServer\logs mkdir dist\RTKServer\logs
if not exist dist\RTKServer\data mkdir dist\RTKServer\data
if not exist dist\RTKServer\raw mkdir dist\RTKServer\raw
if exist web xcopy /E /I /Y web dist\RTKServer\web >nul

copy /Y config.yaml.example dist\RTKServer\config.yaml.example >nul
if exist config.yaml (
  copy /Y config.yaml dist\RTKServer\config.yaml >nul
) else (
  copy /Y config.yaml.example dist\RTKServer\config.yaml >nul
)
copy /Y README.md dist\RTKServer\README.md >nul
copy /Y install_service.bat dist\RTKServer\install_service.bat >nul
copy /Y run.bat dist\RTKServer\run.bat >nul

echo.
echo Build completed: dist\RTKServer\
echo Start with: dist\RTKServer\RTKServer.exe

endlocal
