@echo off
REM Jour J : lance tout ce que la soutenance montre, chacun dans sa fenetre, puis ouvre le parcours.
REM   base du catalogue (Docker) -> routeur :8100 -> application :8501 -> parcours :8090
REM A lancer 15 minutes avant de passer : le premier chargement des modeles prend du temps.
cd /d "%~dp0.."
set PY=%CD%\.venv\Scripts\python.exe

if not exist "%PY%" (
    echo Environnement .venv introuvable : voir l'installation dans le README.
    pause & goto :eof
)

REM Un port deja pris = un ancien lancement ou un autre projet (ex. un autre Streamlit sur 8501).
REM Sans ce controle, le nouveau serveur echoue en silence et l'ancien repond a sa place :
REM un routeur d'avant l'ajout d'un module repond "Module inconnu", localhost:8501 montre un autre projet.
set OCCUPE=
for %%P in (8100 8501 8090) do (
    netstat -ano | findstr /R /C:":%%P .*LISTENING" >nul && (
        echo Le port %%P est deja occupe : un ancien lancement ou un autre projet tourne encore.
        set OCCUPE=1
    )
)
if defined OCCUPE (
    echo.
    echo Fermer ces programmes, puis relancer ce script. Pour voir qui occupe un port :
    echo     netstat -ano ^| findstr :8501      puis   tasklist /FI "PID eq ^<numero^>"
    pause & goto :eof
)

echo [1/4] Base du catalogue (Docker)
docker compose up -d db || echo     Docker indisponible : la base ne repondra pas, les autres modules servent quand meme.

echo [2/4] Routeur sur http://127.0.0.1:8100
start "NutriScope - routeur" cmd /k "set GATEWAY_PROFILS=demo&& set PYTHONPATH=src\back&& "%PY%" -m uvicorn gateway.main:app --port 8100 --app-dir src/back"

echo [3/4] Application sur http://localhost:8501
start "NutriScope - application" cmd /k "cd /d src\front && "%PY%" -m streamlit run app.py --server.headless true --server.port 8501"

echo [4/4] Parcours sur http://localhost:8090
start "NutriScope - parcours" cmd /k ""%PY%" -m http.server 8090 --bind 127.0.0.1 --directory soutenance"

timeout /t 4 >nul
start "" "http://localhost:8090/parcours-nutriscope.html"
echo.
echo Tout est lance. Verifier sur le parcours : Etape 7, bouton "Sante des modules".
echo Pour arreter : fermer les trois fenetres, puis  docker compose stop db
