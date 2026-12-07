"""
Module d'essai écrit avec Flask (application WSGI, synchrone).

Volontairement « non conforme » :
- ses erreurs sont des pages HTML (comportement par défaut de Flask) ;
- sa route de santé s'appelle /sante, pas /health.

    GET /v1/scores/{code}   → {"code", "nutriscore": "E"}
    GET /v2/scores/{code}   → {"code", "nutriscore": {"grade", "score"}, "details": {...}}
    GET /sante

Lancement seul : flask --app modules.demo_flask.app run --port 8002   (depuis src/)
"""

from flask import Blueprint, Flask, abort

SCORES = {
    "3017620422003": {"grade": "E", "score": 26, "sucres_g": 56.3},
    "5449000000996": {"grade": "E", "score": 19, "sucres_g": 10.6},
    "3274080005003": {"grade": "A", "score": -1, "sucres_g": 0.0},
}


def find_score(code: str) -> dict:
    score = SCORES.get(code)
    if score is None:
        # Flask turns this into an HTML page: <title>404 Not Found</title> … <p>description</p>
        abort(404, description=f"Aucun score pour {code}")
    return score


v1 = Blueprint("v1", __name__, url_prefix="/v1")
v2 = Blueprint("v2", __name__, url_prefix="/v2")


@v1.get("/scores/<code>")
def score_v1(code: str) -> dict:
    return {"code": code, "nutriscore": find_score(code)["grade"]}


@v2.get("/scores/<code>")
def score_v2(code: str) -> dict:
    score = find_score(code)
    return {
        "code": code,
        "nutriscore": {"grade": score["grade"], "score": score["score"]},
        "details": {"sucres_g": score["sucres_g"]},
    }


app = Flask(__name__)
app.register_blueprint(v1)
app.register_blueprint(v2)


@app.get("/sante")
def sante() -> dict:
    return {"etat": "ok"}
