"""
Le script de recensement doit reconnaître chaque module sans qu'on lui dise rien,
et ne jamais perdre ce qui a été écrit à la main dans un manifeste.
"""

import shutil
import tomllib
from pathlib import Path

import pytest

from gateway.registry import add_module_paths, read_manifests
from gateway.scan import main, scan_module

FIXTURES = Path(__file__).parent / "fixtures" / "modules"
add_module_paths(read_manifests(FIXTURES))


@pytest.mark.parametrize("module, framework, health, errors", [
    ("demo_fastapi", "fastapi", "/health", "json"),
    ("demo_flask", "flask", "/sante", "html"),   # health route under another name
    ("demo_brut", "asgi", "", "texte"),          # no framework, no health route
])
def test_scan_detects_framework_health_and_error_style(module, framework, health, errors):
    values, _ = scan_module(FIXTURES / module)
    assert (values["framework"], values["health"], values["native_errors"]) == (framework, health, errors)


def test_scan_keeps_hand_written_fields_and_lists_collective_modules_first(tmp_path):
    # Run on a copy: the scan rewrites manifests.
    modules = tmp_path / "modules"
    shutil.copytree(FIXTURES, modules)
    main(modules, tmp_path / "docs")

    manifest = tomllib.loads((modules / "demo_flask" / "module.toml").read_text(encoding="utf-8"))["module"]
    assert (manifest["origine"], manifest["pythonpath"]) == ("collectif", ["../.."])
    rewritten = tomllib.loads((modules / "demo_fastapi" / "module.toml").read_text(encoding="utf-8"))["module"]
    assert rewritten["planned"] and rewritten["partial"]  # route tables survive the rewrite
    assert "# Un dossier qui ne contient que son manifeste" in (modules / "demo_biblio" / "module.toml").read_text(encoding="utf-8")
    table = (tmp_path / "docs" / "modules.md").read_text(encoding="utf-8")
    rows = [line.split("|")[1].strip(" `") for line in table.splitlines() if line.startswith("| `")]
    assert rows == ["demo_biblio", "demo_flask", "demo_brut", "demo_fastapi", "demo_vitrine"]  # collectif, mixte, perso
