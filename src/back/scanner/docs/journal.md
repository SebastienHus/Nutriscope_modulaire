# Journal du scanner

## 27/11/2026 — mise en place

- **Fait** : branche `feature/tp18-scanner` créée depuis la branche TP 18 ; module autonome
  `scanner/` (son `pyproject.toml`, `outils/` et `data/` de l'atelier copiés sans modification).
- **Problème** : l'atelier attend `outils/` et `data/` à la racine du dépôt. On les met dans
  `scanner/` pour garder tout le scanner au même endroit ; les commandes se lancent donc
  depuis `scanner/`.
- **Suite** : palier 0, premier appel au modèle de vision.

## 27/11/2026 — palier 0, premier contact

Photo 10 (Bonne Maman, pâte à tartiner), `qwen3-vl:8b-instruct` dans Ollama 0.40.14 (Docker),
température 0, script `essais/palier0_premier_contact.py`.

| Essai | Image envoyée | Latence | Tokens entrée | Tokens sortie | Valeurs justes |
|---|---|---|---|---|---|
| 1er appel (modèle à charger) | 671 × 1200 px, 101 Ko | 15,0 s | 1058 | 182 | 9 / 9 |
| 2e appel (modèle chargé) | 671 × 1200 px, 101 Ko | 5,1 s | 1058 | 182 | 9 / 9 |
| réduite à 800 px | 447 × 800 px, 40 Ko | 6,8 s | 1058 | 181 | 9 / 9 |

- **Fait** : une lecture réelle, juste sur les 9 nutriments.
- **Problème** : réduire l'image ne change **pas** le nombre de tokens (1058 dans les deux cas).
  Hypothèse à vérifier : Ollama redimensionne lui-même l'image avant le modèle. La réduction
  ne fait alors gagner que du poids à l'envoi, pas des tokens. Le premier appel est 3 fois plus
  lent : il faut l'exclure des chronos (faire un appel « à blanc » avant de mesurer).
- **Suite** : palier 1, `scanner_etiquette` qui rend le contrat.

Vérifié ensuite dans `notebooks/01_palier0_premier_contact.ipynb` : même à 224 × 400 px,
l'image coûte 1 058 tokens et les 9 valeurs restent justes. Ollama redimensionne bien l'image.

## 27/11/2026 — palier 1, lire et rendre le contrat

- **Fait** : `scanner_etiquette` en six fichiers (contrat, image, consigne, vision, extraction,
  workflow). `pytest outils` : 95 tests passés. Mesure `palier1` sur les 22 photos :
  99 % de justesse (197/198), 0 valeur inventée, 1 manquée, 0 exception ; 6,6 s, 1 695 tokens
  en entrée et 150 en sortie par photo, soit 0,00054 $ par photo au prix OpenRouter.
- **Problème** : nom reconnu 0/22 (le tableau ne porte pas le nom, le modèle rend null au lieu
  d'inventer) ; `inferieur_a` faux sur 3 photos (03, 16, 19 : le « < » oublié) ; sel manqué
  sur la photo 06 (tableau coupé en deux blocs).
- **Suite** : palier 2, valider la lecture et relancer quand un contrôle échoue.
  Notebooks d'étape et agrégateur ajoutés : `notebooks/00_agregateur.ipynb` refait tout le chemin.
