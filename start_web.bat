@echo off
REM DocuMind — web arayüzü (venv + bağımlılık + otomatik port)
chcp 65001 >nul 2>&1
setlocal EnableExtensions
set "ROOT=%~dp0"
cd /d "%ROOT%"

set "VENV_PY=%ROOT%.venv\Scripts\python.exe"

set "BOOTSTRAP="
where py >nul 2>&1 && set "BOOTSTRAP=py -3" && goto :have_py
where python >nul 2>&1 && set "BOOTSTRAP=python" && goto :have_py
echo.
echo [HATA] Python bulunamadi. https://www.python.org/downloads/ adresinden kurun.
echo        Kurulumda "Add python.exe to PATH" secenegini isaretleyin.
echo.
pause
exit /b 1

:have_py

if not exist "%VENV_PY%" (
  echo.
  echo [DocuMind] Sanal ortam olusturuluyor (.venv^)...
  %BOOTSTRAP% -m venv "%ROOT%.venv"
  if not exist "%VENV_PY%" (
    echo [HATA] Sanal ortam olusturulamadi.
    pause
    exit /b 1
  )
)

"%VENV_PY%" -c "import uvicorn, fastapi" 2>nul
if errorlevel 1 (
  echo.
  echo [DocuMind] Paketler yukleniyor (ilk seferde 1-2 dakika surebilir^)...
  "%VENV_PY%" -m pip install --upgrade pip -q
  "%VENV_PY%" -m pip install -r "%ROOT%requirements.txt"
  if errorlevel 1 (
    echo [HATA] pip install basarisiz. Internet baglantinizi kontrol edin.
    pause
    exit /b 1
  )
)

REM Port: run_web.py bos port secer (8765 doluysa 8766, ...)
REM Istege bagli: set WEB_PORT=9000

"%VENV_PY%" "%ROOT%run_web.py"

echo.
echo Sunucu durdu.
pause
endlocal
