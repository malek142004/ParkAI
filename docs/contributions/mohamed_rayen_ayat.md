# Mohamed Rayen Ayat — MLOps

Mon rôle dans ParkAI : faire en sorte que le modèle sorti du notebook soit bien celui qui tourne dans la simulation et sur la carte, sans erreur de version ni fichier abîmé.

## Ce que j'ai fait
- **Versions des modèles.** Chaque modèle a un numéro de version et une empreinte SHA-256, notés dans un manifest : `models/manifest.json` pour le Fog (0.9.0) et `models/places/manifest.json` pour le CNN (1.0.0).
- **Contrôle au chargement.** Dans `simulation/sim/models.py`, l'empreinte du fichier est recalculée et comparée à celle du manifest. Si elles sont différentes, le modèle est refusé. S'il n'y a pas de manifest, le programme signale que l'empreinte n'a pas été vérifiée.
- **Déploiement sur la carte.** J'ai décrit le chemin complet dans `models/README.md` : notebook → `.tflite` → `model_data.h` → ESP32-CAM.
- **Mesures après compression int8.** J'ai suivi la taille, la justesse et le temps d'inférence pour voir ce que la compression fait gagner et ce qu'elle coûte.

## Résultats
- **CNN int8 :** 30,3 Ko au lieu de 93,0 Ko, soit environ 3 fois plus petit. La perte est de 0,8 point, sous la limite de 2 points fixée.
- **MLP Fog int8 :** 3 400 octets, avec une erreur de 1,84 point.
- **Sur l'ESP32-CAM :** la carte affiche au démarrage `READY … modele=31040 octets`. Cette taille permet de vérifier que le modèle embarqué correspond à celui du notebook.
- **Limite actuelle :** l'inférence prend 483 ms par place, alors que la cible était de 50 ms. Les noyaux utilisés n'ont pas les optimisations ESP-NN.

## Pour la soutenance finale
Préparer la version 1.1.0 du CNN, réentraînée avec les photos de la maquette, avec son propre manifest.
