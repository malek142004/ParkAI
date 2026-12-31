# Données

Aucun gros fichier dans Git : les jeux de données sont sur Kaggle.

| Jeu | Usage | Taille | Licence | Lien |
|---|---|---|---|---|
| UCI « Parking Birmingham » (id 482) | régression Fog (occupation à +30 min) | 35 717 relevés, 30 parkings, 04/10–19/12/2016 | Open Government Licence | https://archive.ics.uci.edu/dataset/482/parking+birmingham |
| `parkai-places-32x32` | entraînement du CNN | 10 000 images (2 500 par classe) | données générées par notre simulateur | [lien Kaggle à coller] |
| `parkai-places-benchmark` | évaluation finale seulement (jamais pour régler) | 10 000 images, autres voitures, plus de nuit | idem | [lien Kaggle à coller] |

Contrôle d'intégrité : MD5 du fichier Birmingham `5a2c9c3da7b86d7ca05c7933c5b2d558`.

## Découpage sans fuite

- Images : par **scène** (les 4 imagettes d'une même photo restent dans le même ensemble).
- Birmingham : entraînement ≤ 20/11, validation 21/11–02/12, test 05/12–19/12 ;
  4 parkings entiers retirés pour le benchmark (BHMBCCSNH01, BHMNCPNHS01, Bull Ring, Others-CCCPS105a).

Régénérer les images : `cd simulation && python3 tools/generate_dataset.py --zip` (et `--benchmark --zip`).
