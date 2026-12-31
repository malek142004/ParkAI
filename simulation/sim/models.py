"""Chargement des vrais modèles produits par les notebooks (Kaggle / Colab).

- Classification des places : fichier .tflite int8 (CNN, entrée 32x32 en niveaux de gris).
- Prévision du Fog : fichier .json (régression linéaire) ou .tflite (petit réseau).

Chaque modèle est vérifié avec le fichier models/manifest.json écrit par le notebook :
version + empreinte SHA-256 (cahier des charges, section C4 « Intégrité »).
"""
import hashlib
import json
import math
import os
import time

from . import config as C


# ---------------------------------------------------------------------------- intégrité
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def verify_model(path):
    """Vérifie l'empreinte du modèle dans manifest.json (même dossier). Renvoie (version, message)."""
    manifest = os.path.join(os.path.dirname(os.path.abspath(path)), "manifest.json")
    if not os.path.exists(manifest):
        return "inconnue", f"pas de manifest.json à côté de {os.path.basename(path)} : empreinte non vérifiée"
    with open(manifest, encoding="utf-8") as f:
        data = json.load(f)
    name = os.path.basename(path)
    entry = next((e for e in data.values() if isinstance(e, dict) and e.get("fichier") == name), None)
    if entry is None:
        return "inconnue", f"{name} absent de manifest.json : empreinte non vérifiée"
    real = sha256(path)
    if entry.get("sha256") and entry["sha256"] != real:
        raise ValueError(f"{name} : l'empreinte SHA-256 ne correspond pas au manifest "
                         f"(fichier modifié ou corrompu). Attendu {entry['sha256'][:12]}…, obtenu {real[:12]}…")
    return entry.get("version", "inconnue"), f"{name} v{entry.get('version', '?')} : empreinte SHA-256 vérifiée"


# ---------------------------------------------------------------------------- interpréteur TFLite
def _load_interpreter(path):
    errors = []
    for loader in ("ai_edge_litert", "tflite_runtime", "tensorflow"):
        try:
            if loader == "ai_edge_litert":
                from ai_edge_litert.interpreter import Interpreter
            elif loader == "tflite_runtime":
                from tflite_runtime.interpreter import Interpreter
            else:
                import tensorflow as tf
                Interpreter = tf.lite.Interpreter
            return Interpreter(model_path=path)
        except ImportError as e:
            errors.append(f"{loader}: {e}")
    raise ImportError("Impossible de lire un fichier .tflite : installez TensorFlow "
                      "(python3 -m pip install tensorflow) ou ai-edge-litert.\n" + "\n".join(errors))


class TFLiteModel:
    """Enveloppe autour de l'interpréteur : gère la quantification int8 en entrée et en sortie."""

    def __init__(self, path, interpreter=None):
        import numpy as np
        self.np = np
        self.path = path
        self.it = interpreter or _load_interpreter(path)
        self.it.allocate_tensors()
        self.inp = self.it.get_input_details()[0]
        self.out = self.it.get_output_details()[0]
        self.input_shape = tuple(self.inp["shape"])
        self.quantized = self.inp["dtype"] in (np.int8, np.uint8)

    def run(self, x):
        """x : tableau float32 déjà prétraité (mêmes règles que dans le notebook)."""
        np = self.np
        x = np.asarray(x, dtype=np.float32).reshape(self.input_shape)
        if self.quantized:
            scale, zero = self.inp["quantization"]
            info = np.iinfo(self.inp["dtype"])
            x = np.clip(np.round(x / scale + zero), info.min, info.max).astype(self.inp["dtype"])
        self.it.set_tensor(self.inp["index"], x)
        self.it.invoke()
        y = self.it.get_tensor(self.out["index"])
        if self.out["dtype"] in (np.int8, np.uint8):
            scale, zero = self.out["quantization"]
            y = (y.astype(np.float32) - zero) * scale
        return y.reshape(-1)


# ---------------------------------------------------------------------------- classifieurs d'images
def _softmax(v):
    m = max(v)
    e = [math.exp(a - m) for a in v]
    s = sum(e)
    return [a / s for a in e]


class ImageClassifierBase:
    """Interface commune : predict_images([4 images PIL 32x32]) -> [(classe, confiance)] x 4."""
    name = "modèle"
    version = "?"
    last_ms = 0.0

    def predict_images(self, images):
        raise NotImplementedError


class TFLitePlacesClassifier(ImageClassifierBase):
    """Le CNN int8 du notebook. Prétraitement : niveaux de gris, valeurs / 255, forme (1, 32, 32, 1)."""

    def __init__(self, path, classes=None, interpreter=None):
        self.version, self.check = verify_model(path) if interpreter is None else ("test", "interpréteur de test")
        self.model = TFLiteModel(path, interpreter)
        self.classes = list(classes or self._classes_from_manifest(path) or C.CLASSES)
        self.name = f"CNN int8 {os.path.basename(path)} v{self.version}"

    @staticmethod
    def _classes_from_manifest(path):
        manifest = os.path.join(os.path.dirname(os.path.abspath(path)), "manifest.json")
        if os.path.exists(manifest):
            with open(manifest, encoding="utf-8") as f:
                for e in json.load(f).values():
                    if isinstance(e, dict) and e.get("fichier") == os.path.basename(path) and e.get("classes"):
                        return e["classes"]
        return None

    def predict_images(self, images):
        np = self.model.np
        t0 = time.perf_counter()
        out = []
        for img in images:
            x = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
            y = [float(v) for v in self.model.run(x[None, :, :, None])]
            probs = y if abs(sum(y) - 1.0) < 0.05 and min(y) >= -1e-3 else _softmax(y)
            k = max(range(len(probs)), key=lambda j: probs[j])
            out.append((self.classes[k], probs[k]))
        self.last_ms = (time.perf_counter() - t0) * 1000
        return out


class FunctionClassifier(ImageClassifierBase):
    """Pour tester n'importe quel modèle Python : fn(liste d'images PIL) -> [(classe, confiance)]."""

    def __init__(self, fn, name="modèle Python"):
        self.fn = fn
        self.name = name
        self.version = "test"

    def predict_images(self, images):
        t0 = time.perf_counter()
        out = [(str(label), float(conf)) for label, conf in self.fn(images)]
        self.last_ms = (time.perf_counter() - t0) * 1000
        return out


# ---------------------------------------------------------------------------- Fog
class TFLiteFogModel:
    """Petit réseau de régression du Fog : entrée = fog.features(...) (7 valeurs), sortie = occupation 0..1."""

    def __init__(self, path, interpreter=None):
        self.version, self.check = verify_model(path) if interpreter is None else ("test", "interpréteur de test")
        self.model = TFLiteModel(path, interpreter)
        self.name = f"réseau int8 {os.path.basename(path)} v{self.version}"

    def __call__(self, x):
        return float(self.model.run([x])[0])
