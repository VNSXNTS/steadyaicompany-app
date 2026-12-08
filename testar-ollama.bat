@echo off
chcp 65001 >nul
rem Windows: confere se o Ollama esta ligado e faz uma pergunta real pelo mesmo codigo dos agentes (custo zero).
cd /d "%~dp0backend"
"..\.venv313\Scripts\python.exe" testar_ollama.py
echo.
pause
