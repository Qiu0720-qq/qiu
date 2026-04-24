@echo off
setlocal
cd /d %~dp0

if exist RTKServer.exe (
  if not exist config.yaml (
    if exist config.yaml.example (
      copy /Y config.yaml.example config.yaml >nul
    )
  )
  if not exist logs mkdir logs
  if not exist data mkdir data
  if not exist raw mkdir raw

  RTKServer.exe
  set "EXIT_CODE=%ERRORLEVEL%"
  endlocal & exit /b %EXIT_CODE%
)

where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (
    echo.
    echo Python was not found. Install Python 3.11+ and retry.
    endlocal & exit /b 1
  )
)

if not exist config.yaml (
  copy /Y config.yaml.example config.yaml >nul
)

if not exist logs mkdir logs
if not exist data mkdir data
if not exist raw mkdir raw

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
  echo Dependency installation failed. Please check pip, Python, and network access, then retry.
  set "EXIT_CODE=1"
  endlocal & exit /b %EXIT_CODE%
)

python -c "import fastapi, uvicorn, yaml, pydantic" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Required modules are still missing after installation.
  echo Please run: python -m pip install -r requirements.txt
  set "EXIT_CODE=1"
  endlocal & exit /b %EXIT_CODE%
)

python -m app.main
set "EXIT_CODE=%ERRORLEVEL%"

endlocal & exit /b %EXIT_CODE%
