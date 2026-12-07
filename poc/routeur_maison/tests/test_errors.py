"""
Le cœur du routeur : lire le message d'erreur de n'importe quel module.
Trois cas, chacun un piège différent.
"""

import json

from gateway.errors import error_body, extract_detail


def test_fastapi_422_list_becomes_one_readable_line():
    # FastAPI's validation error is a LIST of dicts, not a string.
    body = json.dumps({"detail": [
        {"loc": ["path", "code"], "msg": "String should match pattern '^\\d{8,14}$'", "type": "string_pattern_mismatch"},
    ]}).encode()
    detail = extract_detail(422, "application/json", body)
    assert detail == "code: String should match pattern '^\\d{8,14}$'"
    assert error_body(422, detail, "m")["code"] == "validation_error"


def test_flask_html_page_gives_its_description_not_the_markup():
    # Flask's default error page: <p> holds the description given to abort().
    body = b"<!doctype html>\n<html lang=en>\n<title>404 Not Found</title>\n<h1>Not Found</h1>\n<p>Aucun score pour 42</p>\n"
    assert extract_detail(404, "text/html; charset=utf-8", body) == "Aucun score pour 42"


def test_empty_body_falls_back_to_http_phrase():
    # Some modules answer an error with no body at all.
    assert extract_detail(503, "", b"") == "Service Unavailable"
