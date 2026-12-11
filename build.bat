@echo off
chcp 65001 > nul
REM Build MultiObjectExtractor.exe via PyInstaller (onefile, windowed).
REM Uses goto/label only, no powershell inside if-blocks.

setlocal
set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

echo [1/4] Cleaning previous build...
REM dist holds user data (config.json, logs, output). Never delete the folder, only the old EXE.
tasklist /FI "IMAGENAME eq MultiObjectExtractor.exe" | find /I "MultiObjectExtractor.exe" > nul
if not errorlevel 1 goto :RUNNING
if exist build rmdir /s /q build
if exist "dist\MultiObjectExtractor.exe" del /f /q "dist\MultiObjectExtractor.exe"
if exist "dist\MultiObjectExtractor.exe" goto :LOCKED

echo [2/4] Verifying icon ...
if not exist "assets\logo_mark.ico" goto :NOICO

echo [3/4] Running PyInstaller ...
python -m PyInstaller --clean --noconfirm MultiObjectExtractor.spec
if errorlevel 1 goto :BUILDFAIL

if not exist "dist\MultiObjectExtractor.exe" goto :NOEXE

echo [4/4] Verifying embedded icon ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Add-Type -AssemblyName System.Drawing; [System.Drawing.Icon]::ExtractAssociatedIcon((Resolve-Path 'dist\MultiObjectExtractor.exe').Path).ToBitmap().Save((Join-Path (Get-Location) 'dist\_icon_check.png'))"

REM Rename trick to bust Explorer icon cache.
move /Y "dist\MultiObjectExtractor.exe" "dist\__tmp__.exe" > nul
move /Y "dist\__tmp__.exe" "dist\MultiObjectExtractor.exe" > nul

echo.
echo === SUCCESS ===
echo EXE: dist\MultiObjectExtractor.exe
echo Icon check PNG: dist\_icon_check.png
echo.
goto :END

:RUNNING
echo [ERROR] MultiObjectExtractor.exe is running. Close the app and build again.
goto :END

:LOCKED
echo [ERROR] Could not delete dist\MultiObjectExtractor.exe (file locked).
goto :END

:NOICO
echo [ERROR] assets\logo_mark.ico not found. Run assets/make_logo.py first.
goto :END

:BUILDFAIL
echo [ERROR] PyInstaller failed. See logs above.
goto :END

:NOEXE
echo [ERROR] EXE was not produced.
goto :END

:END
pause
endlocal
