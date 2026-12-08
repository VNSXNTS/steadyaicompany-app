@echo off
chcp 65001 >nul
rem Windows: troca a senha do painel pelo terminal. A senha e digitada so aqui e nao aparece na tela.
rem (Tambem da para trocar pelo painel: Configuracoes, Trocar senha.)
cd /d "%~dp0"
if not exist ".venv313\Scripts\python.exe" ( echo Rode instalar.bat primeiro. & pause & exit /b 1 )
cd backend
echo Contas cadastradas:
"..\.venv313\Scripts\python.exe" -m app.cli list-users
echo.
set /p EMAIL=Digite o e-mail da conta: 
"..\.venv313\Scripts\python.exe" -m app.cli set-password %EMAIL%
echo.
pause
