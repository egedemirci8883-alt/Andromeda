@echo off
setlocal
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" (
  echo Python 3.12 bulunamadi.
  exit /b 1
)
if not "%~1"=="" goto command
"%PY%" -I -B -X utf8 "%~dp0app.py" doctor
exit /b %errorlevel%
:command
"%PY%" -I -B -X utf8 "%~dp0app.py" %*
exit /b %errorlevel%
