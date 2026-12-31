# Islem Tellili — données

> Relis et complète cette fiche avec tes propres mots avant de la pousser.

## Ce que j'ai fait
- Jeux de données et licences : `data/README.md` (UCI Parking Birmingham, `parkai-places-32x32`, `parkai-places-benchmark`).
- Génération des images des places : `simulation/tools/generate_dataset.py` et la caméra virtuelle `simulation/sim/camera.py`.
- Découpage sans fuite : par scène pour les images, par date et par parking pour Birmingham ; un benchmark jamais vu (10 000 images, plus de nuit).
- Outil pour les vraies photos de la maquette : `simulation/tools/capture_photos.py`.

## Résultats
- 10 000 images d'entraînement (2 500 par classe) + 10 000 images de benchmark.
- Birmingham : 35 717 relevés, 30 parkings, MD5 vérifié.

## Point appris en S5
Sur la maquette papier, le sol est blanc alors que le simulateur dessine un sol sombre : le CNN ne reconnaît pas les places libres.
Pour la soutenance finale : 50 à 100 photos de la maquette avec `capture_photos.py`, étiquetées, pour réentraîner.

## À faire avant de pousser
Coller les liens Kaggle des deux jeux d'images dans `data/README.md` (cases « [lien Kaggle à coller] »).
