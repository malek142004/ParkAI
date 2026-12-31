"""Tests de la phase 0 : caméra virtuelle, générateur, chargement des modèles, profil horaire.

Lancer depuis le dossier parkai_sim :  python3 -m unittest discover -s tests -v
"""
import csv
import hashlib
import json
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from sim import camera                                    # noqa: E402
from sim import config as C                               # noqa: E402
from sim.models import FunctionClassifier, verify_model   # noqa: E402
from sim.simulation import Simulation                     # noqa: E402

try:
    import numpy as np
except ImportError:      # numpy n'est utile que pour les tests du lecteur .tflite
    np = None


def _write(path, data):
    with open(path, "wb" if isinstance(data, bytes) else "w", encoding=None if isinstance(data, bytes) else "utf-8") as f:
        f.write(data)


def _read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


class FakeInterpreter:
    """Imite tf.lite.Interpreter pour un modèle int8 : renvoie des scores fixés à l'avance."""

    def __init__(self, logits, in_shape=(1, 32, 32, 1)):
        self.logits = np.array(logits, dtype=np.float32)
        self.in_shape = in_shape
        self.received = None

    def allocate_tensors(self):
        pass

    def get_input_details(self):
        return [{"index": 0, "shape": np.array(self.in_shape), "dtype": np.int8, "quantization": (1 / 255.0, -128)}]

    def get_output_details(self):
        return [{"index": 1, "dtype": np.int8, "quantization": (1 / 256.0, -128)}]

    def set_tensor(self, index, value):
        self.received = value

    def invoke(self):
        pass

    def get_tensor(self, index):
        return np.clip(np.round(self.logits / (1 / 256.0) - 128), -128, 127).astype(np.int8)[None, :]


class CameraTests(unittest.TestCase):
    def test_capture_donne_4_images_32x32(self):
        s = Simulation(seed=2, accuracy=1.0)
        s.run(1.5)
        self.assertIsNotNone(s.esp32.last_crops)
        self.assertEqual(len(s.esp32.last_crops), 4)
        for img in s.esp32.last_crops:
            self.assertEqual(img.size, (32, 32))
            self.assertEqual(img.mode, "L")

    def test_nuit_plus_sombre_que_jour(self):
        s = Simulation(seed=2, accuracy=1.0)
        rng = random.Random(0)
        day, _ = camera.capture(s.world, False, rng)
        s.world.forced_night = True
        night, _ = camera.capture(s.world, False, rng)
        lit, _ = camera.capture(s.world, True, rng)
        mean = lambda im: sum(im.getdata()) / (im.width * im.height)
        self.assertLess(mean(night), mean(day))
        self.assertLess(mean(night), mean(lit))


class GeneratorTests(unittest.TestCase):
    def test_jeu_equilibre_et_manifest(self):
        import generate_dataset as g
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "ds")
            counts, scenes = g.generate(out, 25, seed=3, variant="train")
            self.assertEqual(counts, {c: 25 for c in C.CLASSES})
            rows = _read_csv(os.path.join(out, "manifest.csv"))
            self.assertEqual(len(rows), 100)
            for r in rows[:10]:
                self.assertTrue(os.path.exists(os.path.join(out, r["fichier"])))
            # plusieurs images peuvent venir de la même scène : c'est la clé du découpage sans fuite
            self.assertLess(len({r["scene"] for r in rows}), 100)


class ModelLoadingTests(unittest.TestCase):
    @unittest.skipIf(np is None, "numpy absent")
    def test_lecteur_tflite_int8(self):
        from sim.models import TFLitePlacesClassifier
        fake = FakeInterpreter([0.05, 0.80, 0.10, 0.05])
        clf = TFLitePlacesClassifier("modele_test.tflite", interpreter=fake)
        s = Simulation(seed=2, accuracy=1.0)
        s.run(1.5)
        preds = clf.predict_images(s.esp32.last_crops)
        self.assertEqual([p[0] for p in preds], ["V"] * 4)
        self.assertAlmostEqual(preds[0][1], 0.80, delta=0.01)
        self.assertEqual(fake.received.dtype, np.int8)        # entrée bien quantifiée en int8
        self.assertEqual(fake.received.shape, (1, 32, 32, 1))

    @unittest.skipIf(np is None, "numpy absent")
    def test_fog_reseau_tflite(self):
        from sim.fog import Predictor
        from sim.models import TFLiteFogModel
        p = Predictor()
        p.nn = TFLiteFogModel("fog_test.tflite", interpreter=FakeInterpreter([0.7], in_shape=(1, 6)))
        self.assertAlmostEqual(p.predict(9 * 60, 0.5, 0.3), 0.7, delta=0.01)

    def test_empreinte_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "places_int8.tflite")
            _write(path, b"modele")
            digest = hashlib.sha256(b"modele").hexdigest()
            _write(os.path.join(tmp, "manifest.json"),
                   json.dumps({"places": {"fichier": "places_int8.tflite", "version": "1.0.0", "sha256": digest}}))
            version, msg = verify_model(path)
            self.assertEqual(version, "1.0.0")
            _write(path, b"modele modifie")
            with self.assertRaises(ValueError):
                verify_model(path)

    def test_fog_lineaire_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "fog_linear.json")
            _write(path, json.dumps({"weights": [0.1, 0, 0, 0, 0, 0.9, 0]}))
            s = Simulation(seed=1)
            s.fog.predictor.load_model(path)
            self.assertAlmostEqual(s.fog.predictor.predict(600, 0.5, 0.2), 0.55, places=6)

    def test_profil_horaire_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "profil.csv")
            _write(path, "heure;occupation\n8.0;0.2\n12.0;0.9\n16.5;0.4\n")
            s = Simulation(seed=1)
            s.world.load_profile_csv(path)
            s.world.clock_min = 10 * 60
            self.assertAlmostEqual(s.world.target_occupancy(), 0.55, places=6)
            s.world.clock_min = 22 * 60
            self.assertLess(s.world.target_occupancy(), 0.1)


class EndToEndTests(unittest.TestCase):
    """Un vrai petit modèle (scikit-learn) entraîné sur les images générées, branché dans le simulateur."""

    @unittest.skipIf(np is None, "numpy absent")
    def test_modele_entraine_dans_la_simulation(self):
        try:
            from sklearn.neural_network import MLPClassifier
        except ImportError:
            self.skipTest("scikit-learn absent")
        import generate_dataset as g
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "ds")
            g.generate(out, 250, seed=5, variant="train")
            rows = _read_csv(os.path.join(out, "manifest.csv"))
            X = np.stack([np.asarray(Image.open(os.path.join(out, r["fichier"])), np.float32).ravel() / 255
                          for r in rows])
            y = [r["classe"] for r in rows]
        mlp = MLPClassifier(hidden_layer_sizes=(96,), max_iter=300, random_state=0).fit(X, y)

        def fn(images):
            x = np.stack([np.asarray(im, np.float32).ravel() / 255 for im in images])
            proba = mlp.predict_proba(x)
            return [(mlp.classes_[k], float(p[k])) for p, k in zip(proba, proba.argmax(1))]

        s = Simulation(seed=4, classifier=FunctionClassifier(fn, "MLP de test"))
        s.run(1)
        s.cmd_car()
        s.run(16)
        self.assertEqual(s.world.gt.count("V"), 1)
        self.assertIn("V", s.uno.cam_states, "le modèle doit voir la voiture garée")
        self.assertEqual(s.uno.entries, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
