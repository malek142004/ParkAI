"""Enregistre des photos de la vraie maquette depuis l'ESP32-CAM (exemple CameraWebServer).

1. Téléverser l'exemple CameraWebServer (Fichier → Exemples → ESP32 → Camera), modèle CAMERA_MODEL_AI_THINKER,
   avec le nom et le mot de passe du Wi-Fi ; le moniteur série affiche l'adresse, par ex. http://192.168.1.42
2. Lancer :  python tools/capture_photos.py --ip 192.168.1.42 --n 150 --periode 1
   Changer la scène (voitures, objets, lampe) entre les photos. Les images vont dans photos_reelles/.
3. Étiqueter ensuite chaque place dans photos_reelles/etiquettes.csv (créé vide, une ligne par photo).
"""
import argparse
import csv
import os
import time
import urllib.request


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", required=True, help="adresse affichée par CameraWebServer")
    ap.add_argument("--n", type=int, default=150, help="nombre de photos")
    ap.add_argument("--periode", type=float, default=1.0, help="secondes entre deux photos")
    ap.add_argument("--out", default="photos_reelles")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rows = []
    for k in range(1, a.n + 1):
        name = f"scene_{k:04d}.jpg"
        with urllib.request.urlopen(f"http://{a.ip}/capture", timeout=5) as r:
            data = r.read()
        with open(os.path.join(a.out, name), "wb") as f:
            f.write(data)
        rows.append([name, "", "", "", "", "jour"])
        print(f"{k}/{a.n} {name} ({len(data) // 1024} Ko)")
        time.sleep(a.periode)
    path = os.path.join(a.out, "etiquettes.csv")
    if not os.path.exists(path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["fichier", "place1", "place2", "place3", "place4", "eclairage"])
            w.writerows(rows)
    print(f"Photos dans {a.out}/ ; remplir {path} avec L, V, M ou A pour chaque place.")


if __name__ == "__main__":
    main()
