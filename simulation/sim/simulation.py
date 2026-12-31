"""Assemble le monde, les capteurs, l'Edge (ESP32-CAM + Uno), le Fog et les mesures.

Cette classe ne dépend pas de pygame : elle sert à la fois à l'affichage (main.py)
et aux tests automatiques sans écran (tests/).
"""
import random

from . import config as C
from .actuators import Actuators
from .edge import DelayedLink, ESP32Cam, SimulatedClassifier, UnoController
from .fog import FogNode
from .metrics import EventLog, LatencyTracker
from .sensors import SensorSet
from .world import Car, World


class Simulation:
    def __init__(self, seed=42, accuracy=None, log_folder=None, classifier=None):
        self.rng = random.Random(seed)
        Car._next_id = 1                      # numéros de voitures à partir de 1 à chaque simulation
        self.world = World(seed=seed)
        self.act = Actuators()
        self.sensors = SensorSet(self.rng)
        self.uart_to_uno = DelayedLink("UART ESP32→Uno")
        self.uart_to_esp = DelayedLink("UART Uno→ESP32")
        self.mqtt_up = DelayedLink("MQTT Edge→Fog")
        self.mqtt_down = DelayedLink("MQTT Fog→Edge")
        self.esp32 = ESP32Cam(self.rng, classifier or SimulatedClassifier(self.rng, accuracy),
                              self.uart_to_uno, self.mqtt_up)
        self.uno = UnoController(self.act, self.uart_to_esp)
        self.fog = FogNode(self.rng, self.mqtt_down)
        self.latency = LatencyTracker()
        self.log = EventLog(log_folder)
        self.readings = {}
        self._measured_change = [0.0] * 4
        self._alarm_prev = False
        self.paused = False
        self.bridge = None                    # pont série vers le vrai Uno (simulation hybride)

    @property
    def now(self):
        return self.world.t

    def _event(self, source, text):
        self.log.add(self.now, self.world.clock_str(), source, text)

    def step(self, dt=C.DT):
        w = self.world
        w.update(dt, self.act)
        now = w.t
        self.readings = self.sensors.read_all(w, dt)

        # ESP32-CAM : capture + inférence (1 image/s)
        self.esp32.update(now, w, self.act.lamps_on, self.fog.online)

        # liaisons : Uno -> ESP32 -> Fog, puis Fog -> ESP32 -> Uno
        for msg in self.uart_to_esp.poll(now):
            self.esp32.forward_to_fog(msg, now, self.fog.online)
        for msg in self.mqtt_up.poll(now):
            self.fog.receive(msg, now, w.clock_min)
        self.fog.update(now, w.clock_min)
        for msg in self.mqtt_down.poll(now):
            if self.fog.online:
                self.esp32.forward_to_uno(msg, now)
        inbox = self.uart_to_uno.poll(now)

        # Arduino Uno : décisions et actions
        self.uno.step(now, dt, self.readings, inbox)
        self.act.update(dt)

        # vrai Arduino Uno branché en USB (option --uno) : mêmes entrées, vraies actions
        if self.bridge is not None:
            self.bridge.sync(self)
            for path, sec in self.bridge.latency:
                self.latency.record(path, sec)
            self.bridge.latency.clear()
            for src, text in self.bridge.log:
                self._event(src, text)
            self.bridge.log.clear()

        # ---- mesures (ce code « triche » : il connaît la vérité, uniquement pour mesurer)
        for i in range(4):
            if self.uno.cam_states[i] == w.gt[i] and w.gt_changed_at[i] > self._measured_change[i]:
                self.latency.record("Image → LED place", now - w.gt_changed_at[i])
                self._measured_change[i] = w.gt_changed_at[i]
        if self.uno.alarm and not self._alarm_prev and self.sensors.mq2.crossed_at is not None:
            self.latency.record("Fumée → alarme", now - self.sensors.mq2.crossed_at)
        self._alarm_prev = self.uno.alarm
        for path, s in self.uno.latency + self.fog.latency:
            self.latency.record(path, s)
        self.uno.latency.clear()
        self.fog.latency.clear()

        # ---- journal
        for src, text in self.uno.log + self.fog.log:
            self._event(src, text)
        self.uno.log.clear()
        self.fog.log.clear()
        for _, src, text in w.events:
            self._event(src, text)
        w.events.clear()

    def run(self, seconds, dt=C.DT):
        for _ in range(int(round(seconds / dt))):
            self.step(dt)

    # ---------------------------------------------------------------- commandes (clavier, démo, tests)
    def cmd_car(self, misparked=False, park_time=None):
        car = self.world.spawn_car(misparked=misparked, park_time=park_time)
        self._event("Monde", f"Voiture {car.id} arrive" + (" (va mal se garer)" if misparked else ""))

    def cmd_pedestrian(self):
        self.world.spawn_pedestrian()
        self._event("Monde", "Un piéton traverse l'entrée")

    def cmd_object(self):
        p = self.world.toggle_object()
        self._event("Monde", f"Carton posé sur la place {p + 1}" if p is not None else "Carton retiré")

    def cmd_smoke(self, on=None):
        on = (not self.world.smoke_active) if on is None else on
        self.world.set_smoke(on)
        self._event("Monde", "Départ de fumée !" if on else "Fumée arrêtée")

    def cmd_leave(self):
        car = self.world.force_leave()
        if car:
            self._event("Monde", f"Voiture {car.id} quitte sa place")

    def cmd_night(self):
        self.world.forced_night = not self.world.forced_night
        self._event("Monde", "Nuit forcée" if self.world.forced_night else "Retour à l'heure normale")

    def cmd_fog(self, online=None):
        self.fog.online = (not self.fog.online) if online is None else online
        self._event("Fog", "Nœud Fog EN LIGNE" if self.fog.online else "Nœud Fog HORS LIGNE (panne simulée)")

    def cmd_auto(self):
        self.world.auto_traffic = not self.world.auto_traffic
        self._event("Monde", "Trafic automatique " + ("activé" if self.world.auto_traffic else "désactivé"))

    def cmd_clock_speed(self, factor):
        self.world.clock_speed = max(0.25, min(30.0, self.world.clock_speed * factor))
