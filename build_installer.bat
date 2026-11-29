@echo off
setlocal
cd /d "%~dp0"
call :build > build_log.txt 2>&1
if errorlevel 1 (
 type build_log.txt
 echo BUILD FAILED. Send build_log.txt.
) else (
 type build_log.txt
 echo SUCCESS: release\DMZ_Tracker_Setup_V19.exe
 explorer "%CD%\release"
)
pause
exit /b
:build
py -3 -m pip install mss pillow pytesseract pyinstaller || exit /b 1
set "OCR=C:\Program Files\Tesseract-OCR"
if not exist "%OCR%\tesseract.exe" set "OCR=C:\Program Files (x86)\Tesseract-OCR"
if not exist "%OCR%\tesseract.exe" exit /b 2
if not exist "%OCR%\tessdata\kor.traineddata" exit /b 3
if not exist "%OCR%\tessdata\eng.traineddata" exit /b 3
robocopy "%OCR%" ocr /E
if errorlevel 8 exit /b 4
"%CD%\ocr\tesseract.exe" --list-langs --tessdata-dir "%CD%\ocr\tessdata" || exit /b 5
py -3 -m PyInstaller --noconfirm --clean --onedir --windowed --icon dmz.ico --add-data "dmz.ico;." --add-data "ocr;ocr" --add-data "update_repo.txt;." --name DMZ_Tracker dmz_tracker.py || exit /b 6
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" exit /b 7
"%ISCC%" installer.iss || exit /b 8
if not exist release\DMZ_Tracker_Setup_V19.exe exit /b 9
exit /b 0
