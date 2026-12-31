"""Pont série entre le simulateur et le VRAI Arduino Uno (simulation hybride, suivi S5).

Le simulateur joue le monde (voitures, caméra virtuelle, CNN, Fog). Il envoie au vrai Uno ce que
celui-ci recevrait dans la maquette : l'état des 4 places (ESP32-CAM), la valeur du MQ-2, le message
du Fog et la distance du HC-SR04 virtuel. Le vrai Uno décide et commande les vrais actionneurs
(servo, feu, buzzer). Son vrai HC-SR04 ajoute une voiture dans la simulation quand on approche la main.

Protocole (texte, 115200 bauds) : voir firmware/uno/parkai_uno/parkai_uno.ino.

Délais mesurés ici (aller-retour USB compris, donc une borne haute) :
  « Uno réel : voiture → barrière »  envoi de la détection virtuelle -> « EV OUVERT S » reçu
  « Uno réel : fumée → buzzer »      envoi d'un MQ-2 au-dessus du seuil -> « EV ALARME » reçu
"""
import queue
import threading
import time

from . import config as C

PATH_GATE = "Uno réel : voiture → barrière"
PATH_SMOKE = "Uno réel : fumée → buzzer"
C.TARGETS_S.setdefault(PATH_GATE, 1.0)
C.TARGETS_S.setdefault(PATH_SMOKE, 0.2)


class SerialPort:
    """Enveloppe pyserial ; import retardé pour que le simulateur marche sans pyserial."""

    def __init__(self, port, baud=115200):
        import serial  # pip install pyserial
        self.serial = serial
        self.name, self.baud = port, baud
        self.s = None
        self.lock = threading.Lock()
        self.open()

    def open(self):
        with self.lock:
            try:
                if self.s is not None:
                    self.s.close()
            except Exception:
                pass
            self.s = self.serial.Serial(self.name, self.baud, timeout=0.1, write_timeout=0.5)

    def write_line(self, text):
        with self.lock:
            self.s.write((text + "\n").encode("ascii"))

    def read_line(self):
        s = self.s
        if s is None:
            time.sleep(0.1)
            return None
        raw = s.readline()
        return raw.decode("ascii", "replace").strip() if raw else None

    def close(self):
        with self.lock:
            if self.s is not None:
                self.s.close()
                self.s = None


class UnoBridge:
    def __init__(self, port, clock=time.perf_counter, wait_ready_s=4.0):
        self.port = port if not isinstance(port, str) else SerialPort(port)
        self.name = port if isinstance(port, str) else "port de test"
        self.clock = clock
        self.lines = queue.Queue()
        self.running = True
        self.ready = False
        self.connected = True
        self.disconnects = 0
        self._last_reopen = -10.0
        self.status = {}            # dernier « ST » : b, feu, al, libres, fog, hc
        self.last_event = "—"
        self.uno_us = {}            # délais internes au Uno (µs) : ouverture, alarme
        self.rtt_ms = None
        self.real_arrivals = 0
        self.log = []               # (source, texte) à recopier dans le journal du simulateur
        self.latency = []           # (chemin, secondes)
        self._sent = {}
        self._t_send = {}
        self._gate_sent_at = None
        self._smoke_sent_at = None
        self._last_fog = -10.0
        self._last_ping = -10.0
        self._ping_id = 0
        self._ping_t = {}
        self._last_spawn = -10.0
        self._prev_sim_present = False
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()
        t_end = self.clock() + wait_ready_s           # le Uno redémarre quand le port s'ouvre
        while not self.ready and self.clock() < t_end:
            self._drain(None)
            time.sleep(0.02)

    # ------------------------------------------------------------------ lecture en arrière-plan
    def _reader(self):
        while self.running:
            try:
                line = self.port.read_line()
            except Exception as e:  # câble débranché ou port en cours de réouverture
                if self.connected:
                    self.lines.put(f"ERR {type(e).__name__}")
                time.sleep(0.5)
                continue
            if line:
                self.lines.put(line)

    def _write(self, text):
        """Écrit une ligne ; si la liaison USB casse, le simulateur continue et on retente plus tard."""
        if not self.connected:
            return False
        try:
            self.port.write_line(text)
            return True
        except Exception as e:
            self.connected = False
            self.ready = False
            self.disconnects += 1
            self._sent.clear()
            self.log.append(("Uno réel", f"liaison USB perdue ({type(e).__name__}) : nouvelle tentative dans 2 s"))
            return False

    def _try_reconnect(self, now):
        if self.connected or now - self._last_reopen < 2.0 or not hasattr(self.port, "open"):
            return
        self._last_reopen = now
        try:
            self.port.open()
            self.connected = True
            self.log.append(("Uno réel", "port USB rouvert, attente du message READY"))
        except Exception:
            pass

    def _send(self, key, text, force=False):
        if force or self._sent.get(key) != text:
            if self._write(text):
                self._sent[key] = text
                return True
        return False

    # ------------------------------------------------------------------ à chaque pas de simulation
    def sync(self, sim):
        now = sim.now
        if not self.connected:
            self._try_reconnect(now)
            self._drain(sim)
            return
        r = sim.readings
        # les voitures déjà entrées mais pas encore garées occupent une place libre (comme pour le Uno simulé)
        states = list(sim.uno.cam_states)
        for _ in range(len(getattr(sim.uno, "in_transit", []))):
            if "L" in states:
                states[states.index("L")] = "V"
        self._send("P", "P " + "".join(states))
        mq2 = int(r.get("mq2", 0))
        mq2_bucket = mq2 // 10 * 10
        if self._send("G", f"G {mq2_bucket}") and mq2 >= C.MQ2_ALARM_ON and self._smoke_sent_at is None \
                and not self.status.get("al"):
            self._smoke_sent_at = self.clock()
        if sim.fog.online and now - self._last_fog >= 1.0:          # battement de cœur du Fog
            self._send("F", f"F {1 if sim.fog.orange else 0}", force=True)
            self._last_fog = now
        hc = float(r.get("hcsr04_cm", 999.0))
        present = hc < C.HCSR04_DETECT_CM
        self._send("C", f"C {hc:.0f}" if present else "C 999")
        if present and not self._prev_sim_present and not self.status.get("b"):
            self._gate_sent_at = self.clock()
        self._prev_sim_present = present
        if now - self._last_ping >= 2.0:
            self._ping_id += 1
            self._ping_t[self._ping_id] = self.clock()
            self._write(f"T {self._ping_id}")
            self._last_ping = now
        self._drain(sim)

    def _drain(self, sim):
        while True:
            try:
                line = self.lines.get_nowait()
            except queue.Empty:
                return
            self._handle(line, sim)

    def _handle(self, line, sim):
        parts = line.split()
        if not parts:
            return
        t = self.clock()
        if parts[0] == "READY":
            self.ready = True
            self.log.append(("Uno réel", "connecté : " + " ".join(parts[1:])))
        elif parts[0] == "ST":
            for kv in parts[1:]:
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    self.status[k] = v if k == "feu" else _num(v)
        elif parts[0] == "R" and len(parts) > 1:
            t0 = self._ping_t.pop(_num(parts[1]), None)
            if t0 is not None:
                self.rtt_ms = (t - t0) * 1000
        elif parts[0] == "EV" and len(parts) > 1:
            ev = parts[1]
            self.last_event = " ".join(parts[1:])
            if ev == "OUVERT":
                src = parts[2] if len(parts) > 2 else "?"
                if len(parts) > 3:
                    self.uno_us["ouverture"] = _num(parts[3])
                self.status["b"] = 1
                if src == "S" and self._gate_sent_at is not None:
                    self.latency.append((PATH_GATE, t - self._gate_sent_at))
                self._gate_sent_at = None
                self.log.append(("Uno réel", "barrière réelle ouverte" + (" (vrai capteur)" if src == "R" else "")))
            elif ev == "ALARME":
                if len(parts) > 2:
                    self.uno_us["alarme"] = _num(parts[2])
                if self._smoke_sent_at is not None:
                    self.latency.append((PATH_SMOKE, t - self._smoke_sent_at))
                self._smoke_sent_at = None
                self.status["al"] = 1
                self.log.append(("Uno réel", "ALARME : buzzer et barrière réels activés"))
            elif ev == "FIN_ALARME":
                self.status["al"] = 0
                self.log.append(("Uno réel", "fin d'alarme"))
            elif ev == "ARRIVEE":
                self.real_arrivals += 1
                if sim is not None and sim.now - self._last_spawn >= 5.0:
                    self._last_spawn = sim.now
                    sim.cmd_car()
                    self.log.append(("Uno réel", "vrai HC-SR04 : voiture ajoutée à la simulation"))
            elif ev == "REFUS":
                self.log.append(("Uno réel", "parking complet : barrière réelle reste fermée"))
            elif ev == "MAL_GAREE":
                self.log.append(("Uno réel", f"voiture mal garée place {parts[2] if len(parts) > 2 else '?'} : bips"))
        elif parts[0] == "ERR":
            if self.connected:
                self.connected = False
                self.ready = False
                self.disconnects += 1
                self._sent.clear()
                self.log.append(("Uno réel", "liaison série perdue (" + line[4:60] + ") : nouvelle tentative dans 2 s"))

    def close(self):
        self.running = False
        try:
            self.port.close()
        except Exception:
            pass


def _num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except ValueError:
        return v
