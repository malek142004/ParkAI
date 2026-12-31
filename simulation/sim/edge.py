"""Niveau Edge : l'ESP32-CAM (IA de vision) et l'Arduino Uno (capteurs, décisions, actions).

La logique de UnoController est écrite comme le futur firmware : elle ne lit que
les capteurs et les messages reçus, jamais la « vérité » du monde simulé.
"""
import glob
import os

from . import config as C


class DelayedLink:
    """Liaison avec latence (UART ou MQTT) : un message n'arrive qu'après son délai."""

    def __init__(self, name):
        self.name = name
        self.queue = []

    def send(self, msg, now, delay_s):
        self.queue.append((now + delay_s, msg))

    def poll(self, now):
        ready = [m for t, m in self.queue if t <= now]
        self.queue = [(t, m) for t, m in self.queue if t > now]
        return ready


# ---------------------------------------------------------------------------- classifieurs
class SimulatedClassifier:
    """Remplace le CNN int8 tant qu'il n'est pas entraîné (ne regarde pas l'image).

    Il renvoie la bonne classe avec une probabilité qui dépend de l'éclairage
    (valeurs dans config.py), sinon une autre classe avec une confiance plus basse.
    """

    name = "classifieur simulé (pas encore de modèle)"
    version = "-"

    def __init__(self, rng, accuracy=None):
        self.rng = rng
        self.accuracy = accuracy

    def predict(self, true_label, dark, lamps_on):
        acc = self.accuracy
        if acc is None:
            acc = C.ACC_DAY if not dark else (C.ACC_NIGHT_LIT if lamps_on else C.ACC_NIGHT_DARK)
        if self.rng.random() < acc:
            return true_label, self.rng.uniform(0.80, 0.99)
        other = self.rng.choice([c for c in C.CLASSES if c != true_label])
        return other, self.rng.uniform(0.40, 0.75)


class ReplayModelClassifier:
    """Pour brancher le VRAI modèle (séances S4-S5).

    Pour chaque place, on tire une image de test de la vraie classe dans
    dossier/<L|V|M|A>/ et on la donne au modèle. `model_fn(chemin_image)` doit
    renvoyer (classe, confiance) : par exemple une fonction qui charge l'image,
    la réduit à 32x32 en niveaux de gris et appelle l'interpréteur TFLite int8.
    """

    def __init__(self, rng, folder, model_fn):
        self.rng = rng
        self.model_fn = model_fn
        self.images = {c: sorted(glob.glob(os.path.join(folder, c, "*"))) for c in C.CLASSES}
        missing = [c for c, v in self.images.items() if not v]
        if missing:
            raise FileNotFoundError(f"Pas d'images de test pour les classes {missing} dans {folder}")

    def predict(self, true_label, dark, lamps_on):
        return self.model_fn(self.rng.choice(self.images[true_label]))


# ---------------------------------------------------------------------------- ESP32-CAM
class ESP32Cam:
    def __init__(self, rng, classifier, uart_to_uno, mqtt_up):
        self.rng = rng
        self.classifier = classifier
        self.uart_to_uno = uart_to_uno
        self.mqtt_up = mqtt_up
        self.next_frame = 0.0
        self.last_pred = [("L", 1.0)] * 4
        self.states = ["L"] * 4            # état envoyé à l'Uno (après le seuil de rejet)
        self.rejected = [False] * 4
        self.rejections = 0
        self.last_inference_ms = 0.0       # temps simulé sur l'ESP32
        self.pc_inference_ms = 0.0         # temps réel mesuré sur le PC (vrai modèle)
        self.last_image = None             # « photo » complète (PIL)
        self.last_crops = None             # 4 imagettes 32x32 données au modèle
        self.frames = 0

    @property
    def uses_images(self):
        return hasattr(self.classifier, "predict_images")

    def update(self, now, world, lamps_on, fog_online):
        if now < self.next_frame:
            return
        self.next_frame = now + C.CAMERA_PERIOD_S
        self.frames += 1
        # la caméra virtuelle photographie la maquette virtuelle (voir sim/camera.py)
        from . import camera
        self.last_image, self.last_crops = camera.capture(world, lamps_on, self.rng)
        if self.uses_images:
            preds = self.classifier.predict_images(self.last_crops)
            self.pc_inference_ms = getattr(self.classifier, "last_ms", 0.0)
        else:
            dark = world.is_dark()
            preds = [self.classifier.predict(world.gt[i], dark, lamps_on) for i in range(4)]
        infer_s = sum(self.rng.uniform(*C.INFERENCE_MS_PER_PLACE) for _ in range(4)) / 1000.0
        self.last_pred = preds
        self.last_inference_ms = infer_s * 1000
        # seuil de rejet : si le modèle hésite, on garde l'état précédent de la place
        for i, (label, conf) in enumerate(preds):
            self.rejected[i] = conf < C.CONF_MIN
            if self.rejected[i]:
                self.rejections += 1
            else:
                self.states[i] = label
        states = list(self.states)
        # seul l'état des places sort de la caméra, jamais l'image
        self.uart_to_uno.send({"type": "places", "states": states, "conf": [p[1] for p in preds],
                               "t_capture": now}, now, infer_s + C.UART_MS / 1000.0)
        if fog_online:
            self.mqtt_up.send({"type": "places", "states": states, "t_sent": now + infer_s},
                              now, infer_s + self.rng.uniform(*C.MQTT_MS) / 1000.0)

    def forward_to_fog(self, msg, now, fog_online):
        """Statut venant de l'Uno (UART) relayé vers le Fog (MQTT)."""
        if fog_online:
            msg = dict(msg, t_sent=now)
            self.mqtt_up.send(msg, now, self.rng.uniform(*C.MQTT_MS) / 1000.0)

    def forward_to_uno(self, msg, now):
        """Commande venant du Fog (MQTT) relayée vers l'Uno (UART)."""
        self.uart_to_uno.send(msg, now, C.UART_MS / 1000.0)


# ---------------------------------------------------------------------------- Arduino Uno
class UnoController:
    def __init__(self, act, uart_to_esp):
        self.act = act
        self.uart_to_esp = uart_to_esp
        self.cam_states = ["L"] * 4
        self.cam_conf = [1.0] * 4
        self.in_transit = []           # instants d'entrée des voitures pas encore garées
        self.entries = 0
        self.exits = 0
        self.refusals = 0
        self.alarm = False
        self.alarm_since = None
        self.entry_state = "CLOSED"
        self.presence_since = None
        self.clear_since = None
        self.pending_open_from = None
        self.blocked_last = None       # dernier instant où un véhicule attendait (complet, piéton, barrière en fermeture)
        self.refuse_logged = False
        self.exit_clear_since = None
        self.exit_was_open = False
        self.light_until = -1.0
        self.pir_prev = False
        self.pir_rise = None
        self.fog_orange = False
        self.fog_pred = None
        self.fog_last_msg = None
        self.fog_decision_t = None
        self.pending_fog_t = None      # décision « orange » reçue, pas encore appliquée
        self.feu_prev = "green"
        self.misparked_known = set()
        self.next_status = 0.0
        self.log = []                  # (source, texte) à vider par la simulation
        self.latency = []              # (chemin, secondes) à vider par la simulation

    # nombre de places libres vues par la caméra, moins les voitures déjà entrées mais pas encore garées
    @property
    def free_effective(self):
        return max(0, self.cam_states.count("L") - len(self.in_transit))

    def fog_ok(self, now):
        return self.fog_last_msg is not None and now - self.fog_last_msg < 30.0

    def _receive(self, msg, now):
        if msg["type"] == "places":
            before = sum(1 for s in self.cam_states if s != "L")
            self.cam_states = list(msg["states"])
            self.cam_conf = list(msg["conf"])
            after = sum(1 for s in self.cam_states if s != "L")
            for _ in range(max(0, after - before)):     # une voiture vient de se garer
                if self.in_transit:
                    self.in_transit.pop(0)
        elif msg["type"] == "fog":
            self.fog_last_msg = now
            self.fog_pred = msg["pred"]
            if msg["orange"] and not self.fog_orange:
                self.pending_fog_t = msg["t_decision"]
            self.fog_orange = msg["orange"]
            self.fog_decision_t = msg["t_decision"]

    def step(self, now, dt, r, inbox):
        a = self.act
        for msg in inbox:
            self._receive(msg, now)
        self.in_transit = [t for t in self.in_transit if now - t < 25.0]   # voiture repartie sans se garer

        # ---------------- alarme fumée (prioritaire, ne dépend pas du Fog)
        if not self.alarm and r["mq2"] >= C.MQ2_ALARM_ON:
            self.alarm, self.alarm_since = True, now
            a.buzzer.continuous = True
            a.fan.on = True
            a.entry_gate.command(True)
            a.exit_gate.command(True)
            self.log.append(("Uno", "ALARME FUMÉE : buzzer, ventilateur, barrières ouvertes"))
        elif self.alarm and r["mq2"] < C.MQ2_ALARM_OFF and now - self.alarm_since >= C.ALARM_HOLD_S:
            self.alarm = False
            a.buzzer.continuous = False
            a.fan.on = False
            a.entry_gate.command(False)
            a.exit_gate.command(False)
            self.entry_state = "CLOSING"
            self.log.append(("Uno", "Fin d'alarme : retour au fonctionnement normal"))

        # ---------------- barrière d'entrée (boucle fermée avec le HC-SR04)
        present = r["hcsr04_cm"] < C.HCSR04_DETECT_CM
        if present:
            self.presence_since = self.presence_since if self.presence_since is not None else now
        else:
            self.presence_since = None
        confirmed = self.presence_since is not None and now - self.presence_since >= C.VEHICLE_CONFIRM_S
        vehicle = confirmed and not r["pir"]
        if not self.alarm:
            if self.entry_state == "CLOSED":
                if vehicle and self.free_effective > 0:
                    a.entry_gate.command(True)
                    self.entry_state = "OPEN"
                    # le délai mesuré est celui du système : on ne compte pas l'attente d'une place libre
                    start = self.presence_since
                    if self.blocked_last is not None and self.blocked_last > start:
                        start = self.blocked_last
                    self.pending_open_from = start
                    self.clear_since = None
                    self.refuse_logged = False
                    self.log.append(("Uno", f"Véhicule détecté, {self.free_effective} place(s) libre(s) : ouverture"))
                elif confirmed:
                    self.blocked_last = now
                if vehicle and self.entry_state == "CLOSED" and self.free_effective == 0 and not self.refuse_logged:
                    self.refusals += 1
                    self.refuse_logged = True
                    a.buzzer.beep(now, 0.4)
                    self.log.append(("Uno", "Véhicule refusé : parking complet"))
                elif not present:
                    self.refuse_logged = False
            elif self.entry_state == "OPEN":
                if self.pending_open_from is not None and a.entry_gate.is_open:
                    self.latency.append(("Véhicule → barrière", now - self.pending_open_from))
                    self.pending_open_from = None
                if present:
                    self.clear_since = None
                else:
                    self.clear_since = self.clear_since if self.clear_since is not None else now
                    if now - self.clear_since >= C.GATE_CLOSE_AFTER_S:
                        a.entry_gate.command(False)
                        self.entry_state = "CLOSING"
                        self.entries += 1
                        self.in_transit.append(now)
            elif self.entry_state == "CLOSING":
                if confirmed:
                    self.blocked_last = now
                if a.entry_gate.is_closed:
                    self.entry_state = "CLOSED"

        # ---------------- barrière de sortie (capteur IR)
        if not self.alarm:
            if r["ir_blocked"]:
                a.exit_gate.command(True)
                self.exit_was_open = True
                self.exit_clear_since = None
            elif self.exit_was_open:
                self.exit_clear_since = self.exit_clear_since if self.exit_clear_since is not None else now
                if now - self.exit_clear_since >= C.GATE_CLOSE_AFTER_S:
                    a.exit_gate.command(False)
                    self.exit_was_open = False
                    self.exits += 1

        # ---------------- éclairage à la demande (PIR + LDR)
        dark = r["ldr"] < C.LDR_DARK_ADC
        if r["pir"] and not self.pir_prev:
            self.pir_rise = now
        self.pir_prev = r["pir"]
        if r["pir"] and dark:
            if not a.lamps_on:
                a.lamps_on = True
                if self.pir_rise is not None:
                    self.latency.append(("Piéton → éclairage", now - self.pir_rise))
                self.log.append(("Uno", "Piéton détecté dans le noir : éclairage allumé"))
            self.light_until = now + C.LIGHT_HOLD_S
        elif a.lamps_on and (now > self.light_until or not dark):
            a.lamps_on = False
            self.log.append(("Uno", "Éclairage éteint"))

        # ---------------- LED des places et voitures mal garées
        for i, s in enumerate(self.cam_states):
            a.place_leds[i] = "green" if s == "L" else "red"
            a.place_blink[i] = s == "M"
        misparked = {i for i, s in enumerate(self.cam_states) if s == "M"}
        if misparked - self.misparked_known:
            a.buzzer.beep(now, 2.0)
            self.log.append(("Uno", f"Voiture mal garée (place {', '.join(str(i + 1) for i in sorted(misparked))})"))
        self.misparked_known = misparked

        # ---------------- feu tricolore et afficheur
        if not self.fog_ok(now):
            self.fog_orange = False
        if self.alarm or self.free_effective == 0:
            feu = "red"
        elif self.fog_orange:
            feu = "orange"
        else:
            feu = "green"
        if self.pending_fog_t is not None:
            if feu == "orange":
                self.latency.append(("Prédiction → feu", now - self.pending_fog_t))
            self.pending_fog_t = None          # si le feu est rouge (complet, alarme), le rouge reste prioritaire
        if feu == "orange" and self.feu_prev != "orange":
            self.log.append(("Uno", "Feu orange : le Fog prévoit un parking bientôt complet"))
        self.feu_prev = feu
        a.traffic_light = feu
        if self.alarm:
            a.display.show("FEU")
        elif self.free_effective == 0:
            a.display.show("FULL")
        else:
            a.display.show(f"P{self.free_effective:>3}")

        # ---------------- statut vers l'ESP32 (relayé au Fog) toutes les secondes
        if now >= self.next_status:
            self.next_status = now + 1.0
            self.uart_to_esp.send({"type": "status", "free": self.free_effective, "alarm": self.alarm,
                                   "entries": self.entries, "exits": self.exits}, now, C.UART_MS / 1000.0)
