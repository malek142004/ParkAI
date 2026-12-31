# Mohamed Rayen Ayat — MLOps

> Relis et complète cette fiche avec tes propres mots avant de la pousser.

## Ce que j'ai fait
- Versionnement des modèles : `models/manifest.json` (Fog 0.9.0) et `models/places/manifest.json` (CNN 1.0.0) avec l'empreinte SHA-256 de chaque fichier.
- Vérification automatique au chargement : `simulation/sim/models.py` refuse un modèle dont l'empreinte ne correspond pas.
- Chaîne de déploiement : notebook → `.tflite` → `model_data.h` → ESP32-CAM (voir `models/README.md`).
- Suivi des mesures après compression int8 : taille, justesse, temps d'inférence.

## Résultats
- CNN int8 : 30,3 Ko au lieu de 93,0 Ko (÷ 3,1), perte −0,8 point (cible ≤ 2 points).
- MLP Fog int8 : 3 400 octets, erreur 1,84 point.
- La carte affiche la taille du modèle au démarrage (`READY … modele=31040 octets`), ce qui prouve que c'est le même fichier que dans le notebook.

## Pour la soutenance finale
Nouvelle version 1.1.0 du CNN réentraînée avec les photos de la maquette, avec son manifest.
