"""Niveau Fog : le PC du parking (Raspberry Pi en version produit).

Il reçoit l'état des places (MQTT), garde un historique anonyme, prédit le taux
d'occupation à +30 min et renvoie au parking un ordre « feu orange ».
"""
import json
import math

from . import config as C


def features(clock_min, occ_now, occ_30_ago):
    """Entrées de la régression (les mêmes que pour le modèle entraîné sur Birmingham).

    [1, sin(heure), cos(heure), sin(jour), cos(jour), occupation actuelle, occupation il y a 30 min]
    Le 1 sert de biais au modèle linéaire (JSON) ; le réseau .tflite reçoit les 6 valeurs suivantes.
    """
    h = (clock_min / 60.0) % 24
    day = int(clock_min // (24 * 60)) % 7
    return [1.0,
            math.sin(2 * math.pi * h / 24), math.cos(2 * math.pi * h / 24),
            math.sin(2 * math.pi * day / 7), math.cos(2 * math.pi * day / 7),
            occ_now, occ_30_ago]


class Predictor:
    """Modèle provisoire tant que la régression n'est pas entraînée.

    `load_model(fichier)` charge ensuite le modèle appris :
    - .json  : {"weights": [w0, ..., w6]} dans l'ordre de `features` (régression linéaire) ;
    - .tflite : petit réseau int8, entrée = les 6 valeurs de `features` sans le 1.
    """

    def __init__(self):
        self.weights = None
        self.nn = None
        self.name = "provisoire (profil journalier + persistance)"
        self.check = None

    def load_linear_model(self, path):
        from .models import verify_model
        version, self.check = verify_model(path)
        with open(path, encoding="utf-8") as f:
            self.weights = json.load(f)["weights"]
        if len(self.weights) != 7:
            raise ValueError(f"{path} : 7 poids attendus (biais + 6 entrées), {len(self.weights)} trouvés")
        self.name = f"régression linéaire {path.split('/')[-1]} v{version}"

    def load_model(self, path):
        if path.endswith(".json"):
            self.load_linear_model(path)
        else:
            from .models import TFLiteFogModel
            self.nn = TFLiteFogModel(path)
            self.name, self.check = self.nn.name, self.nn.check

    @staticmethod
    def _profile(h):
        morning = math.exp(-((h - 9.0) ** 2) / 2.5)
        noon = 0.85 * math.exp(-((h - 13.0) ** 2) / 3.0)
        evening = 0.55 * math.exp(-((h - 17.5) ** 2) / 2.0)
        return min(1.0, 0.1 + morning + noon + evening)

    def predict(self, clock_min, occ_now, occ_30_ago):
        if self.nn is not None:
            y = self.nn(features(clock_min, occ_now, occ_30_ago)[1:])
        elif self.weights:
            x = features(clock_min, occ_now, occ_30_ago)
            y = sum(w * v for w, v in zip(self.weights, x))
        else:
            h_future = ((clock_min + C.PREDICT_HORIZON_MIN) / 60.0) % 24
            trend = occ_now - occ_30_ago
            y = 0.45 * self._profile(h_future) + 0.55 * (occ_now + 0.5 * trend)
        return max(0.0, min(1.0, y))


class FogNode:
    def __init__(self, rng, mqtt_down):
        self.rng = rng
        self.mqtt_down = mqtt_down
        self.online = True
        self.predictor = Predictor()
        self.history = []                 # (horloge en min, occupation 0..1), anonyme
        self.next_predict_clock = None
        self.prediction = None
        self.orange = False
        self.pending_checks = []          # (horloge cible, prévision) pour mesurer l'erreur réelle
        self.abs_errors = []
        self.alarm = False
        self.received = 0
        self.log = []
        self.latency = []

    def occupancy_at(self, clock_min):
        best = None
        for c, o in self.history:
            if c <= clock_min:
                best = o
            else:
                break
        return best

    def receive(self, msg, now, clock_min):
        if not self.online:
            return
        self.received += 1
        if "t_sent" in msg:
            self.latency.append(("Edge → Fog", now - msg["t_sent"]))
        if msg["type"] == "places":
            occ = sum(1 for s in msg["states"] if s != "L") / 4.0
            self.history.append((clock_min, occ))
            self.history = [(c, o) for c, o in self.history if clock_min - c <= 30 * 24 * 60]  # 30 jours max
        elif msg["type"] == "status":
            if msg["alarm"] and not self.alarm:
                self.log.append(("Fog", "Alerte fumée reçue : tableau de bord en rouge"))
            self.alarm = msg["alarm"]

    def update(self, now, clock_min):
        if not self.online or not self.history:
            return
        # contrôle de la qualité des prévisions (indicateur O2 : erreur absolue moyenne)
        still = []
        for target, pred in self.pending_checks:
            if clock_min >= target:
                real = self.occupancy_at(target)
                if real is not None:
                    self.abs_errors.append(abs(real - pred))
            else:
                still.append((target, pred))
        self.pending_checks = still

        if self.next_predict_clock is None:
            self.next_predict_clock = clock_min
        if clock_min < self.next_predict_clock:
            return
        self.next_predict_clock = clock_min + C.PREDICT_EVERY_SIM_MIN
        occ_now = self.history[-1][1]
        past = self.occupancy_at(clock_min - 30)
        occ_30 = past if past is not None else self.history[0][1]   # pas encore 30 min d'historique
        self.prediction = self.predictor.predict(clock_min, occ_now, occ_30)
        self.pending_checks.append((clock_min + C.PREDICT_HORIZON_MIN, self.prediction))
        orange = self.prediction >= C.ORANGE_THRESHOLD and occ_now < 1.0
        if orange != self.orange:
            self.log.append(("Fog", f"Prévision {self.prediction:.0%} à +30 min : feu {'orange' if orange else 'normal'}"))
        self.orange = orange
        self.mqtt_down.send({"type": "fog", "orange": orange, "pred": self.prediction, "t_decision": now},
                            now, self.rng.uniform(*C.MQTT_MS) / 1000.0)

    @property
    def mae(self):
        return sum(self.abs_errors) / len(self.abs_errors) if self.abs_errors else None
