"""
Rend le code de tous les modules importable dans le venv : notebooks, uvicorn, scripts.

Écrit dans le site-packages du venv un fichier nutriscope_modules.pth : une ligne par dossier
déclaré dans le `pythonpath` des manifestes, plus le dossier du routeur. Python lit ces
fichiers à chaque démarrage (module `site`) : c'est le mécanisme qu'utilise `pip install -e`.

À relancer après avoir ajouté un module ou changé un `pythonpath`.

Lancement : python src/back/gateway/gateway/paths.py      (depuis la racine du dépôt, venv activé)
"""

import sys
import sysconfig
from pathlib import Path

if __package__ in (None, ""):  # lancé comme script : le paquet gateway n'est pas encore importable
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gateway.registry import MODULES_DIR, read_manifests  # noqa: E402

PTH_NAME = "nutriscope_modules.pth"


def module_folders() -> list[str]:
    folders = [str(MODULES_DIR / "gateway")]
    for info in read_manifests(profiles={"*"}).values():
        folders += [str(folder) for folder in info.pythonpath if str(folder) not in folders]
    return folders


def main() -> None:
    target = Path(sysconfig.get_paths()["purelib"]) / PTH_NAME
    folders = module_folders()
    target.write_text("\n".join(folders) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(folders)} dossiers -> {target}")


if __name__ == "__main__":
    main()
