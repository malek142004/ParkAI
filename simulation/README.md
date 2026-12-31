# ParkAI — simulateur Pygame

Équipe **FBAIs** (4IA1) · projet TinyMLOps « ParkAI : parking intelligent Fog AI ».

Ce simulateur reproduit **tout le système validé dans le cahier des charges**, avant le câblage :
capteurs, ESP32-CAM, Arduino Uno, actionneurs, nœud Fog. Il mesure les **délais** et les compare
aux cibles de la section C3.

![Capture](preview/6_fumee.png)

## Installation

Python 3.9 ou plus récent, puis (sur Mac : `python3`) :

```bash
python3 -m pip install -r requirements.txt     # pygame + pillow
```

## Lancer

```bash
python3 main.py           # mode manuel
python3 main.py --demo    # démonstration automatique des scénarios (≈ 1 min 50)
python3 main.py --auto    # trafic automatique (pour observer le Fog sur une journée)
```

| Touche | Action |
|---|---|
| **V** | une voiture arrive |
| **M** | une voiture arrive et va mal se garer (à cheval sur 2 places) |
| **Q** | une voiture garée quitte sa place |
| **P** | un piéton traverse l'entrée puis longe le trottoir |
| **O** | pose / retire un carton sur une place libre (classe AUTRE) |
| **F** | départ / arrêt de fumée |
| **N** | force la nuit |
| **G** | panne / retour du nœud Fog |
| **A** | trafic automatique |
| **D** | lance la démo |
| **+ / −** | accélère / ralentit l'horloge du parking (1 s réelle = 1 min par défaut) |
| **Espace** | pause |
| **R** | enregistre le rapport des délais (CSV) |
| **Échap** | quitter |

## Ce qui est simulé, et à quoi ça correspond

| Dans le simulateur | Composant réel | Fichier |
|---|---|---|
| Voitures, piétons, carton, fumée, jour/nuit | la maquette | `sim/world.py` |
| HC-SR04 au-dessus de la zone d'arrêt | ultrasons d'entrée | `sim/sensors.py` |
| Faisceau IR | module IR détecteur d'obstacle (sortie) | `sim/sensors.py` |
| PIR (zone orange) | PIR HC-SR501 | `sim/sensors.py` |
| LDR | photorésistance 5 mm | `sim/sensors.py` |
| MQ-2 (réponse lente, ADC 0-1023) | capteur de fumée MQ-2 | `sim/sensors.py` |
| Classifieur des 4 places, 1 image/s | ESP32-CAM, CNN int8 | `sim/edge.py` |
| Logique de décision | firmware de l'Arduino Uno | `sim/edge.py` |
| Barrières (vitesse de rotation), ventilateur, feu, TM1637, LED, buzzer, 74HC595 | actionneurs | `sim/actuators.py` |
| UART et MQTT avec latence | liaisons ESP32 ↔ Uno ↔ Fog | `sim/edge.py` |
| Historique, prévision à +30 min, feu orange | nœud Fog (PC / Raspberry Pi) | `sim/fog.py` |
| Délais mesurés, journaux CSV | surveillance (MLOps) | `sim/metrics.py` |

Tous les seuils et délais sont réglables dans `sim/config.py`.

**Règle respectée par le code : `UnoController` ne lit que les capteurs et les messages reçus**,
jamais la « vérité » du monde simulé. Sa logique pourra donc être recopiée dans le firmware Arduino.

## Ce que la simulation montre déjà

Résultats sur 3 journées simulées en trafic automatique (graines 3, 11 et 21) :

| Délai | Cible | Résultat |
|---|---|---|
| Véhicule → barrière | ≤ 1 s | ≈ 0,65 s en moyenne, 0,72 s au maximum ✅ |
| Fumée → alarme (après le seuil) | ≤ 200 ms | ≤ 20 ms (une boucle de l'Uno) ✅ |
| Piéton → éclairage | ≤ 200 ms | ≤ 20 ms ✅ (sans compter le temps propre du PIR) |
| Edge → Fog | ≤ 100 ms | ≈ 60 ms en moyenne, jusqu'à 100 ms ✅ (à la limite) |
| Prédiction → feu orange | ≤ 1 s | ≈ 0,1 s ✅ |
| Image → LED de la place | ≤ 1 s | ≈ 0,7 s en moyenne, mais **quelques cas au-delà de 1 s** ❌ |

Deux enseignements utiles pour la suite :

1. **À 1 image par seconde, la cible « Image → LED ≤ 1 s » n'est pas toujours tenue.** À 2 images/s
   (`CAMERA_PERIOD_S = 0.5`), le délai moyen tombe à ≈ 0,4 s ; les dépassements restants viennent des
   erreurs du classifieur, qu'un vote sur 2 ou 3 images consécutives pourrait filtrer.
2. **Le modèle provisoire du Fog fait ≈ 19-21 points d'erreur moyenne**, loin de l'objectif O2
   (≤ 10 points) : il faut bien entraîner la vraie régression (jeu de données Birmingham + nos relevés).

## Phase 0 : caméra virtuelle et jeu de données (pour les notebooks)

**La caméra virtuelle** (`sim/camera.py`) photographie la maquette virtuelle une fois par seconde, en
niveaux de gris, avec la lumière du moment (jour, nuit, lampes), du bruit et un léger flou, puis
découpe les 4 places en images **32×32** : c'est l'entrée du CNN. La vignette « Vue ESP32-CAM » en
haut à gauche de la fenêtre montre ces 4 images et la réponse du modèle (vert = juste, rouge = faux,
jaune = rejeté car la confiance est sous `CONF_MIN`, la place garde alors son état précédent).

**Générer le jeu de données** (Islem) :

```bash
python3 tools/generate_dataset.py --zip               # dataset/ + dataset.zip  (2 500 images par classe)
python3 tools/generate_dataset.py --benchmark --zip   # dataset_benchmark/ + .zip (jamais vu, plus de nuit)
```

Chaque dossier contient `L/`, `V/`, `M/`, `A/` et un `manifest.csv` (classe, **scène**, heure, nuit,
lampes, graine). Règle pour le notebook : **découper par scène** (toutes les images d'une même photo
dans le même ensemble), jamais image par image. Le benchmark utilise d'autres voitures et plus de
nuit : il ne sert qu'à l'évaluation finale. Charger les deux .zip sur Kaggle (Create → New Dataset).

Vérification faite : un simple réseau dense (scikit-learn, sans convolution) atteint ≈ 91 % sur des
scènes jamais vues et ≈ 90 % sur le benchmark (93 % le jour, 88 % la nuit). Le CNN doit faire mieux.

⚠️ Ces images sont **synthétiques** : un modèle entraîné uniquement dessus marchera mal sur la vraie
maquette. Les vraies photos de l'ESP32-CAM serviront à le réentraîner et à le tester.

## Brancher les vrais modèles (phase 3)

Les notebooks déposent leurs fichiers dans `models/` avec un `manifest.json` :

```json
{
  "places": {"fichier": "places_int8.tflite", "version": "1.0.0", "sha256": "…",
             "classes": ["L", "V", "M", "A"]},
  "fog":    {"fichier": "fog_linear.json", "version": "1.0.0", "sha256": "…"}
}
```

```bash
python3 -m pip install tensorflow          # pour lire les .tflite
python3 main.py --cls-model models/places_int8.tflite --fog-model models/fog_linear.json \
                --profile models/profil_birmingham.csv --demo
```

Au démarrage, chaque modèle est vérifié (empreinte SHA-256 du manifest) : si le fichier a été modifié,
le simulateur refuse de le charger.

| Modèle | Format | Entrée | Sortie |
|---|---|---|---|
| CNN des places | `.tflite` int8 | image 32×32 en niveaux de gris, valeurs / 255, forme (1, 32, 32, 1) | 4 scores dans l'ordre de `classes` |
| Fog linéaire | `.json` `{"weights": [7 valeurs]}` | `[1, sin h, cos h, sin j, cos j, occ_now, occ_-30]` | occupation à +30 min (0..1) |
| Fog réseau | `.tflite` | les 6 mêmes valeurs, sans le 1 | occupation à +30 min (0..1) |
| Profil horaire | `.csv` `heure;occupation` | — | le trafic automatique suit cette courbe |

(`sim/fog.py:features` donne exactement ces entrées ; le notebook doit utiliser la même fonction.)

Pour essayer un modèle Python quelconque sans .tflite : `FunctionClassifier(fn)` dans `sim/models.py`.

## Simulation hybride avec le vrai Arduino Uno (suivi S5)

Le simulateur joue le monde (voitures, caméra virtuelle, CNN, Fog) ; le **vrai Uno** reçoit par USB ce qu'il
recevrait dans la maquette et commande les **vrais** actionneurs. Son **vrai HC-SR04** ajoute une voiture dans la
simulation quand on approche la main.

1. Téléverser `firmware/uno/parkai_uno/parkai_uno.ino` dans le Uno (même câblage que `test_materiel.ino`).
2. **Fermer le moniteur série** de l'Arduino IDE (un seul programme à la fois peut utiliser le port).
3. Lancer (Windows : `python`, Mac : `python3`) :

```bash
python main.py --uno COM13 --demo
python main.py --uno COM13 --fog-model ../models/fog_linear.json --profile ../models/profil_birmingham.csv --demo
```

| Ce que fait le simulateur | Ce que fait le vrai Uno |
|---|---|
| envoie l'état des 4 places (`P LVMA`) | allume le feu : vert, jaune (Fog « bientôt complet »), rouge (complet) |
| envoie la valeur du MQ-2 (`G 523`) | décide lui-même l'alarme (seuil 400) : buzzer, feu rouge clignotant, barrière ouverte |
| envoie le message du Fog chaque seconde (`F 0/1`) | sans message pendant 3 s : Fog hors ligne, le Uno continue seul |
| envoie la distance du HC-SR04 virtuel (`C 18`) | ouvre la vraie barrière s'il reste une place, sinon refus (2 bips) |
| ajoute une voiture quand le vrai HC-SR04 détecte la main | 3 bips quand une voiture mal garée apparaît |

Le panneau « Uno réel » affiche la barrière et le feu réels, la distance du vrai capteur, le temps de calcul du Uno
(µs) et l'aller-retour USB (ms). Deux délais réels s'ajoutent au tableau : **Uno réel : voiture → barrière** et
**Uno réel : fumée → buzzer** (mesurés côté PC, aller-retour USB compris : c'est une borne haute).

Sans carte, `python -m unittest tests.test_uno_bridge` teste le pont avec un faux Uno (`tests/fake_uno.py`).

## Journaux

Le dossier `logs/` reçoit à chaque lancement :
- `evenements_*.csv` : toutes les décisions (ouverture, refus, alarme, éclairage, feu…) ;
- `delais_*.csv` : moyenne, p95 et maximum de chaque délai, avec « respecte » oui/non.

## Tests automatiques (sans écran)

```bash
python3 -m unittest discover -s tests -v
```

21 tests : les 12 scénarios (entrée, deux voitures, parking complet, piéton, jour/nuit, fumée, panne du
Fog, voiture mal garée, sortie, carton, feu orange, trafic long) et 9 tests de la phase 0 (caméra,
générateur, lecteur .tflite int8, empreinte SHA-256, Fog JSON/.tflite, profil horaire, et un petit
modèle entraîné branché de bout en bout).

`tests/preview.py` génère les captures du dossier `preview/` sans ouvrir de fenêtre.

## Structure

```
parkai_sim/
├── main.py              boucle Pygame, touches
├── requirements.txt
├── sim/
│   ├── config.py        tous les paramètres
│   ├── world.py         la maquette (vérité terrain)
│   ├── sensors.py       HC-SR04, IR, PIR, LDR, MQ-2
│   ├── camera.py        caméra virtuelle (images 32×32 des places)
│   ├── models.py        lecture des modèles .tflite / .json + vérification SHA-256
│   ├── actuators.py     servos, ventilateur, TM1637, buzzer, LED, 74HC595
│   ├── edge.py          ESP32-CAM + Arduino Uno + liaisons
│   ├── fog.py           nœud Fog : historique, prévision, feu orange
│   ├── simulation.py    assemble tout (sans pygame)
│   ├── metrics.py       délais + journaux CSV
│   ├── scenarios.py     démo automatique
│   └── render.py        affichage Pygame
├── tools/
│   └── generate_dataset.py   jeu de données étiqueté pour le notebook du CNN
├── tests/               tests + aperçu sans écran
└── preview/             captures d'écran
```
