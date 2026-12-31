# Yassmine Nouisser — modèle

> Relis et complète cette fiche avec tes propres mots avant de la pousser.

## Ce que j'ai fait
- Notebook 01 (régression Birmingham, occupation à +30 min) : régression linéaire et MLP int8.
- Notebook 02 (`notebooks/ParkAI_02_CNN_places.ipynb`) : CNN 3 convolutions (8/16/32) + dense 32, ≈ 22 400 paramètres, augmentations, EarlyStopping, quantification int8 complète, seuil de rejet.

## Résultats
- CNN : test 98,6 % (float32) et 98,5 % (int8) ; benchmark 97,4 % (float32) et 96,6 % (int8) ; jour 98,9 %, nuit 94,8 %.
- Erreurs principales au benchmark : AUTRE pris pour LIBRE (124) ou VOITURE (108), MAL GARÉE pris pour LIBRE (41).
- Seuil de rejet 0,60 : 93 % des images acceptées au benchmark, justesse 98,8 % sur celles-ci.
- Régression Fog : erreur 1,59 point (test), 1,65 point sur des parkings jamais vus.

## À faire avant de pousser
Sur Kaggle, **File → Download notebook** pour le notebook 01, puis le déposer dans `notebooks/` sous le nom
`ParkAI_01_regression_Birmingham.ipynb`, et coller les liens Kaggle dans `notebooks/README.md`.
