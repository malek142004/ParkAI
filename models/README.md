# Modèles

Déposer ici les fichiers exportés par les notebooks, avec `manifest.json` :

```json
{
  "places": {"fichier": "places_int8.tflite", "version": "1.0.0", "sha256": "…", "classes": ["L", "V", "M", "A"]},
  "fog":    {"fichier": "fog_mlp_int8.tflite", "version": "0.9.0", "sha256": "…"}
}
```

Rangement : `models/manifest.json` + fichiers Fog ; `models/places/manifest.json` + `places_int8.tflite`,
`model_data.h` (tableau C pour l'ESP32-CAM), `metrics.json`, `confusion_benchmark.png`.
```

Le simulateur refuse un modèle dont l'empreinte SHA-256 ne correspond pas au manifest.

| Modèle | Version | Taille | Mesure |
|---|---|---|---|
| `fog_linear.json` | 0.9.0 (candidat) | 7 poids | erreur 1,59 point (test) |
| `fog_mlp_int8.tflite` | 0.9.0 (candidat) | 3 400 octets | erreur 1,84 point (test) |
| `profil_birmingham.csv` | 0.9.0 | — | profil horaire pour le trafic simulé |
| `places_int8.tflite` | 1.0.0 (retenu, S5) | 30,3 Ko (31 040 octets sur la carte) | benchmark 96,6 % (jour 98,9 %, nuit 94,8 %), test 98,5 %, float32 → int8 −0,8 point |

Les fichiers 0.9.0 sont dans l'archive `parkai_models_fog_v0.9.0.zip` produite par le notebook 01 (onglet Output sur Kaggle) ;
les fichiers 1.0.0 du CNN dans `parkai_models_places_v1.0.0.zip` produite par le notebook 02.

## Chaîne de déploiement (TinyMLOps)

1. Notebook Kaggle → `places_int8.tflite` + `model_data.h` + `manifest.json` (SHA-256, version).
2. Le simulateur vérifie l'empreinte avant de charger (`simulation/sim/models.py`) : un fichier modifié est refusé.
3. `model_data.h` est copié à côté de `firmware/esp32cam/parkai_esp32cam/parkai_esp32cam.ino`, puis téléversé.
4. Au démarrage, la carte affiche `READY ParkAI-ESP32CAM modele=31040 octets arena_utilisee=12708 octets` :
   la taille confirme que c'est le même fichier que dans le notebook.

Mesures sur l'ESP32-CAM réelle (30/12) : 483 ms par place (cible 50 ms non atteinte : noyaux sans ESP-NN),
flash 14 %, RAM 26 %.
