# ParkAI — parking intelligent Fog AI

Équipe **FBAIs** (4IA1) · module Introduction à la robotique / TinyMLOps · encadrant : Ammar Ahmed

ParkAI surveille un parking de 4 places. Une **IA compressée en int8 tourne dans la caméra**
(ESP32-CAM) et donne l'état de chaque place (LIBRE, VOITURE, MAL GARÉE, AUTRE) en moins d'une seconde.
Un **nœud Fog local** (Raspberry Pi 4, PC pour la démo) prévoit l'occupation à 30 minutes. Pas de cloud :
les images ne quittent jamais la caméra, et aucune décision de sécurité n'attend le Fog.

## Contenu du dépôt

| Dossier | Contenu | Responsable |
|---|---|---|
| `docs/` | cahier des charges (v1 validé, v2 du suivi S4), fiches de suivi, rapport | Malek |
| `simulation/` | simulateur Pygame : maquette, capteurs, ESP32-CAM, Uno, Fog, délais mesurés | Youssef |
| `notebooks/` | notebooks Kaggle : 01 régression Fog, 02 CNN des places | Yassmine |
| `models/` | modèles exportés (`.tflite` int8, `.json`) + `manifest.json` (version, SHA-256) ; CNN dans `models/places/` | Mohamed Rayen |
| `data/` | description des jeux de données et liens (pas de gros fichiers dans Git) | Islem |
| `firmware/` | programmes de l'Arduino Uno et de l'ESP32-CAM | Malek |

## Installation (Windows ou Mac)

1. Python 3.10 ou 3.11 (python.org, cocher « Add Python to PATH » sous Windows).
2. Dans `simulation/` : `python -m pip install -r requirements.txt` (Mac : `python3`).
3. Pour lire les modèles `.tflite` (`--cls-model`) : `python -m pip install tensorflow`.
4. Arduino IDE 2 ; pour l'ESP32-CAM : cartes « esp32 » d'Espressif version 2.0.17 et bibliothèque « TensorFlowLite_ESP32 ».

## Lancer

```bash
cd simulation
python main.py --demo                                   # simulation seule (aucun matériel)
python main.py --uno COM13 --demo                       # simulation hybride avec le vrai Uno (USB)
python main.py --uno COM13 --cls-model ../models/places/places_int8.tflite \
       --fog-model ../models/fog_linear.json --profile ../models/profil_birmingham.csv --demo
python -m unittest discover -s tests                    # 27 tests automatiques (faux Uno compris)
```

Touches : V voiture, M mal garée, Q départ, P piéton, O carton, F fumée, N nuit, G panne du Fog, D démo,
R rapport des délais (dans `logs/`), Échap quitter. Détails : `simulation/README.md`.

## Programmes des cartes

| Fichier | Carte | Rôle |
|---|---|---|
| `firmware/uno/test_materiel/test_materiel.ino` | Uno | test de chaque composant + premier scénario |
| `firmware/uno/parkai_uno/parkai_uno.ino` | Uno | programme final : barrière, feu, alarme ; protocole série avec le simulateur |
| `firmware/esp32cam/parkai_esp32cam/parkai_esp32cam.ino` | ESP32-CAM | CNN int8 sur la carte (TFLite Micro), temps d'inférence mesuré ; copier `model_data.h` à côté |

## Schémas

**Architecture Fog AI** (Edge vision, Edge contrôle, Fog ; montage de la démo S5) :

![Architecture ParkAI](docs/schemas/architecture.png)

**Câblage du Uno** : HC-SR04 TRIG D7, ECHO D8 · servo D9 · LED rouge D4, jaune D5, verte D6 (220 Ω chacune) · buzzer D12 · tous les GND communs.

![Câblage du Arduino Uno](docs/schemas/cablage_uno.png)

Sans matériel : le même montage se refait sur Wokwi avec `docs/wokwi/diagram.json` (mode d'emploi : `docs/wokwi/README.md`).
Les schémas sont générés par `docs/schemas/make_figs.py`.

## Avancement (suivi S5)

- Cahier des charges v2 (S4) puis version finale S5 (`docs/`).
- Simulation complète (7 scénarios, cas limites, sécurité) et **simulation hybride** avec le vrai Uno.
- IA n° 2, régression Fog (occupation à +30 min) : erreur 1,59 point (test), 1,65 point sur des parkings jamais vus ; MLP int8 de 3,4 Ko.
- IA n° 1, CNN des places int8 : 96,6 % sur le benchmark jamais vu (10 000 images), 30,3 Ko, intégré dans la simulation ; exécution sur l'ESP32-CAM en cours.
- Délais mesurés (simulation hybride) : vrai Uno voiture → barrière 20 ms ; image → LED 0,34 s (max 0,80 s) ; Edge → Fog 60 ms.

## Règles du dépôt

- Chacun pousse **sa** partie avec ses propres commits (l'historique montre qui a fait quoi).
- Aucun mot de passe dans le code : `secrets.h` et `.env` sont exclus par `.gitignore`.
- Pas de gros fichiers : les jeux de données restent sur Kaggle (liens dans `data/README.md`).
- Chaque modèle déposé dans `models/` a sa ligne dans `manifest.json` avec son empreinte SHA-256.

## Équipe et contributions

Qui a fait quoi : [`docs/contributions/`](docs/contributions/README.md) (une fiche par membre, 20 % chacun).
