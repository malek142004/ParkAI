# Youssef Jouini — simulation et tests

> Relis et complète cette fiche avec tes propres mots avant de la pousser.

## Ce que j'ai fait
- Simulateur Pygame (`simulation/`) : parking, capteurs, Edge, nœud Fog, 7 scénarios de démo (entrée, deuxième voiture, piéton, voiture mal garée, nuit, panne du Fog, fumée).
- Simulation hybride avec le vrai Uno : `simulation/sim/uno_bridge.py` (liaison USB, reconnexion automatique), option `--uno COM13`.
- Tests automatiques : `simulation/tests/` (28 tests, dont un faux Uno pour tester la liaison sans matériel).
- Mesure des délais et rapport (touche R) : `simulation/resultats/delais_S5_uno_reel.csv`.

## Résultats (30/12)
- Uno réel : voiture → barrière 19 ms (max 21 ms), fumée → buzzer 20 ms.
- Image → LED 0,70 s (max 0,82 s), Edge → Fog 60 ms (max 96 ms) : toutes les cibles sont respectées.

## Lancer les tests
```
cd simulation
python -m unittest discover -s tests
```
