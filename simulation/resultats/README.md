# Résultats de la simulation hybride (S5)

`delais_S5_uno_reel.csv` : rapport des délais (touche **R**) du 30/12/2026, simulateur + vrai Arduino Uno (COM13),
CNN `places_int8.tflite` v1.0.0 et modèle Fog `fog_linear.json` v0.9.0.

Commande :

```
py -3.12 main.py --uno COM13 --cls-model ../models/places/places_int8.tflite --fog-model ../models/fog_linear.json --profile ../models/profil_birmingham.csv --demo
```

Tous les chemins respectent leur cible. Le calcul du Uno prend 60 µs ; le reste des 20 ms est l'aller-retour USB.
Une autre séance (29/12) a donné image → LED 0,34 s en moyenne (0,80 s max) : la valeur dépend du moment où la voiture
se gare par rapport à l'image suivante (1 image/s).
