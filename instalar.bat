@echo off
chcp 65001 >nul
rem Windows: instala o Steady AI nesta pasta (uma vez, ou depois de atualizar). Precisa de Python 3.13 e Node.js.
rem Usa o Python 3.13 normal: o "free-threaded" (python3.13t) nao tem pacotes prontos e tenta compilar tudo.
cd /d "%~dp0"
if not exist ".venv313\Scripts\python.exe" (
  echo Criando o ambiente Python...
  if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" ( "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -m venv .venv313 ) else ( py -3.13 -m venv .venv313 )
)
echo Instalando o backend...
".venv313\Scripts\python.exe" -m pip install --upgrade pip
".venv313\Scripts\python.exe" -m pip install -r backend\requirements.txt || goto erro
".venv313\Scripts\python.exe" -m pip uninstall -y pyreadline >nul 2>&1
echo Instalando e montando o painel...
cd frontend
call npm ci || goto erro
call npm run build || goto erro
cd ..
echo.
echo Instalado. Agora de dois cliques em iniciar.bat
pause
exit /b 0
:erro
echo.
echo Deu erro acima. Mande uma foto da tela.
pause
exit /b 1
