@echo off
setlocal
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" (
  echo Python 3.12 bulunamadi.
  exit /b 1
)
if not "%~1"=="" goto command
:menu
echo.
echo ANDROMEDA  /  Yerel Qwen
echo 1  Soru sor
echo 2  Durum
echo 3  Okuma izni provasi
echo 4  CSV kod taslagi olustur
echo 5  Incelenen Qwen kodunu test et
echo 6  Gecmis
echo 7  Cline yerel baglanti testi
echo 8  Profil degistirmek icin modeli bellekten bosalt
echo 9  Kendi Python kodunu ve testlerini olustur
echo 0  Cikis
choice /c 1234567890 /n /m "Secim > "
if errorlevel 10 exit /b
if errorlevel 9 (
  "%PY%" -I -B -X utf8 "%~dp0app.py" code
  goto menu
)
if errorlevel 8 (set "ACTION=release") else if errorlevel 7 (set "ACTION=cline-check") else if errorlevel 6 (set "ACTION=history") else if errorlevel 5 (set "ACTION=reviewed") else if errorlevel 4 (set "ACTION=draft") else if errorlevel 3 (set "ACTION=probe") else if errorlevel 2 (set "ACTION=doctor") else (set "ACTION=ask")
"%PY%" -I -B -X utf8 "%~dp0app.py" %ACTION%
goto menu
:command
"%PY%" -I -B -X utf8 "%~dp0app.py" %*
exit /b %errorlevel%
