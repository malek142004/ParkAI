"""Générateur du jeu de données du CNN (images 32x32 des places, déjà étiquetées).

Chaque « scène » est un état aléatoire du parking (voitures bien ou mal garées,
objets, figurines, heure du jour, lampes). La caméra virtuelle la photographie,
les 4 places sont découpées et chaque imagette reçoit l'étiquette de la vérité
terrain du simulateur : LIBRE (L), VOITURE (V), MAL GARÉE (M), AUTRE (A).

Exemples (depuis le dossier parkai_sim) :
    python3 tools/generate_dataset.py                      # dataset/ (2 500 images par classe)
    python3 tools/generate_dataset.py --benchmark          # dataset_benchmark/ (jamais vu, plus de nuit)
    python3 tools/generate_dataset.py --per-class 300 --zip

Le fichier manifest.csv donne pour chaque image : la classe, la scène (pour un
découpage train/val/test SANS fuite : toutes les images d'une même scène vont
dans le même ensemble), l'heure, la nuit, les lampes et la graine.
"""
import argparse
import csv
import os
import random
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim import camera                         # noqa: E402
from sim import config as C                    # noqa: E402
from sim.world import (PLACE_CENTER_Y, Car, Pedestrian, World,  # noqa: E402
                       place_center_x)

PALETTE_TRAIN = [(70, 120, 200), (200, 80, 70), (90, 160, 90), (220, 170, 60), (150, 100, 190),
                 (60, 170, 170), (235, 235, 235), (30, 30, 35), (150, 150, 155), (120, 70, 40)]
PALETTE_BENCH = [(240, 120, 40), (30, 60, 140), (180, 30, 60), (200, 200, 120), (90, 90, 95), (250, 250, 250)]


def _car(rng, palette, variant):
    car = Car(color=rng.choice(palette))
    shrink = 1.1 if variant == "benchmark" else 1.0          # voitures un peu différentes dans le benchmark
    car.length = rng.uniform(52, 70) * shrink
    car.width = rng.uniform(26, 36) * shrink
    car.horizontal = False
    return car


def random_scene(rng, variant):
    """Construit un parking aléatoire. Renvoie (monde, lampes allumées, heure)."""
    w = World(seed=rng.randrange(10**9))
    night_share = 0.55 if variant == "benchmark" else 0.35
    if rng.random() < night_share:
        hour = rng.choice([rng.uniform(19.5, 24), rng.uniform(0, 6)])
    else:
        hour = rng.uniform(7, 18.5)
    w.clock_min = hour * 60
    lamps = w.is_dark() and rng.random() < 0.6
    palette = PALETTE_BENCH if variant == "benchmark" else PALETTE_TRAIN

    taken = set()
    # éventuellement une voiture mal garée, à cheval sur deux places
    if rng.random() < 0.45:
        i = rng.randrange(3)
        car = _car(rng, palette, variant)
        car.misparked = True
        car.state = "PARKED"
        # elle chevauche vraiment la ligne : au moins 8 cm de chaque côté
        half = car.width / 2 - 8
        car.x = place_center_x(i) + C.PLACE_W / 2 + rng.uniform(-half, half)
        car.y = PLACE_CENTER_Y + rng.uniform(-12, 12)
        w.cars.append(car)
        taken |= {i, i + 1}

    for i in range(4):
        if i in taken:
            continue
        roll = rng.random()
        if roll < 0.32:
            continue                                            # place vide
        if roll < 0.70:                                         # voiture bien garée (avec un peu de jeu)
            car = _car(rng, palette, variant)
            car.state = "PARKED"
            car.x = place_center_x(i) + rng.uniform(-14, 14)
            car.y = PLACE_CENTER_Y + rng.uniform(-14, 14)
            w.cars.append(car)
        elif roll < 0.78:                                       # voiture en train d'entrer dans la place
            car = _car(rng, palette, variant)
            car.state = "TURN_IN"
            car.x = place_center_x(i) + rng.uniform(-6, 6)
            car.y = PLACE_CENTER_Y + rng.uniform(25, 85)
            w.cars.append(car)
        elif roll < 0.93:                                       # objet posé
            kind = rng.choice(["carton", "carton", "sac", "cône"])
            size = rng.uniform(16, 40)
            w.add_object(i, kind=kind, w=size, h=size * rng.uniform(0.7, 1.3), shade=rng.randint(60, 230),
                         dx=rng.uniform(-25, 25), dy=rng.uniform(-35, 35))
        else:                                                   # figurine debout sur la place
            p = Pedestrian([(place_center_x(i) + rng.uniform(-30, 30), PLACE_CENTER_Y + rng.uniform(-40, 40))])
            w.peds.append(p)
    w.gt = w._ground_truth()
    return w, lamps, hour


def generate(out, per_class, seed, variant, max_scenes=200000):
    if os.path.exists(out):
        shutil.rmtree(out)
    for c in C.CLASSES:
        os.makedirs(os.path.join(out, c), exist_ok=True)
    counts = {c: 0 for c in C.CLASSES}
    rows = []
    rng = random.Random(seed)
    scene = 0
    while min(counts.values()) < per_class and scene < max_scenes:
        scene += 1
        w, lamps, hour = random_scene(rng, variant)
        _, imgs = camera.capture(w, lamps, rng)
        for i, (label, img) in enumerate(zip(w.gt, imgs)):
            if counts[label] >= per_class:
                continue
            name = f"{variant[0]}{seed}_s{scene:06d}_p{i + 1}.png"
            img.save(os.path.join(out, label, name))
            counts[label] += 1
            rows.append([f"{label}/{name}", label, f"{variant}-{seed}-{scene}", i + 1, f"{hour:.2f}",
                         int(w.is_dark()), int(lamps), seed, variant])
    with open(os.path.join(out, "manifest.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["fichier", "classe", "scene", "place", "heure", "nuit", "lampes", "graine", "jeu"])
        wr.writerows(rows)
    return counts, scene


def main():
    ap = argparse.ArgumentParser(description="Génère le jeu de données d'images 32x32 des places")
    ap.add_argument("--out", default=None, help="dossier de sortie (défaut : dataset ou dataset_benchmark)")
    ap.add_argument("--per-class", type=int, default=2500, help="nombre d'images par classe")
    ap.add_argument("--seed", type=int, default=None, help="graine (défaut : 1, ou 1000 pour le benchmark)")
    ap.add_argument("--benchmark", action="store_true",
                    help="jeu « jamais vu » : autre graine, autres voitures, plus de nuit")
    ap.add_argument("--zip", action="store_true", help="crée aussi une archive .zip à charger sur Kaggle")
    args = ap.parse_args()

    variant = "benchmark" if args.benchmark else "train"
    out = args.out or ("dataset_benchmark" if args.benchmark else "dataset")
    seed = args.seed if args.seed is not None else (1000 if args.benchmark else 1)
    counts, scenes = generate(out, args.per_class, seed, variant)
    print(f"{sum(counts.values())} images dans {out}/ ({scenes} scènes) : " +
          ", ".join(f"{C.CLASS_NAMES[c]} {n}" for c, n in counts.items()))
    if args.zip:
        path = shutil.make_archive(out, "zip", root_dir=out)
        print(f"Archive prête pour Kaggle : {path}")


if __name__ == "__main__":
    main()
