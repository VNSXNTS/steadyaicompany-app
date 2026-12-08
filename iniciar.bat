@echo off
chcp 65001 >nul
rem Windows: liga o Steady AI e abre o painel em http://localhost:8765 (o servidor le o .env sozinho).
cd /d "%~dp0"
if not exist ".venv313\Scripts\python.exe" ( echo Rode instalar.bat primeiro. & pause & exit /b 1 )
cd backend
start "" /min cmd /c "timeout /t 8 >nul & start http://localhost:8765"
"..\.venv313\Scripts\python.exe" -m uvicorn app.main:app --port 8765
pause
