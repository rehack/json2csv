@echo off
cd /d "%~dp0"
for %%f in ("dist\*.exe") do (
    start "" "%%~ff"
    exit /b
)
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw "app.py"
    exit /b
)
py "app.py"
