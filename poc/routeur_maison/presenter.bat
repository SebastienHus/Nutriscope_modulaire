@echo off
REM Lance la démo du routeur maison en un seul processus (mode local), puis ouvre le Swagger.
REM N'utilise que ce dossier : rien d'autre n'est lancé ni modifié.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Installation de l'environnement de la demo...
    python -m venv .venv || goto :erreur
    ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto :erreur
)

echo Tests de la demo :
".venv\Scripts\python.exe" -m pytest -q || goto :erreur

echo.
echo Routeur sur http://127.0.0.1:8100/docs   (Ctrl+C pour arreter)
start "" "http://127.0.0.1:8100/docs"
set GATEWAY_MODE=local
".venv\Scripts\python.exe" -m uvicorn gateway.main:app --app-dir src --host 127.0.0.1 --port 8100
goto :eof

:erreur
echo La demo n'a pas pu demarrer.
pause
