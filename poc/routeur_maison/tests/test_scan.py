"""
Le script de recensement doit reconnaître chaque module sans qu'on lui dise rien.
"""

import pytest

from gateway.registry import MODULES_DIR
from gateway.scan import scan_module


@pytest.mark.parametrize("module, framework, health, errors", [
    ("demo_fastapi", "fastapi", "/health", "json"),
    ("demo_flask", "flask", "/sante", "html"),   # health route under another name
    ("demo_brut", "asgi", "", "texte"),          # no framework, no health route
])
def test_scan_detects_framework_health_and_error_style(module, framework, health, errors):
    values, _ = scan_module(MODULES_DIR / module)
    assert (values["framework"], values["health"], values["native_errors"]) == (framework, health, errors)
