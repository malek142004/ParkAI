"""Actionneurs simulés, avec leur dynamique (un servo met du temps à tourner)."""
from . import config as C


class Servo:
    """Servo de barrière : l'angle suit la consigne à vitesse limitée."""

    def __init__(self, name):
        self.name = name
        self.angle = 0.0          # 0 = fermée, 90 = ouverte
        self.target = 0.0

    def command(self, open_):
        self.target = C.GATE_OPEN_DEG if open_ else 0.0

    def update(self, dt):
        step = C.SERVO_SPEED_DEG_S * dt
        if abs(self.target - self.angle) <= step:
            self.angle = self.target
        else:
            self.angle += step if self.target > self.angle else -step

    @property
    def is_open(self):
        return self.angle >= C.GATE_PASSABLE_DEG

    @property
    def is_closed(self):
        return self.angle <= 1.0


class Fan:
    """Ventilateur 5 V commandé par le module relais."""

    def __init__(self):
        self.on = False
        self.rotor = 0.0

    def update(self, dt):
        if self.on:
            self.rotor = (self.rotor + 720 * dt) % 360


class TM1637:
    """Afficheur 4 chiffres à l'entrée."""

    def __init__(self):
        self.text = "----"

    def show(self, text):
        self.text = f"{text:>4}"[:4]


class Buzzer:
    def __init__(self):
        self.continuous = False
        self.beep_until = -1.0

    def beep(self, now, seconds):
        self.beep_until = max(self.beep_until, now + seconds)

    def is_on(self, now):
        return self.continuous or now < self.beep_until


class Actuators:
    """Tous les actionneurs. LED des places, feu et éclairage passent par le 74HC595."""

    def __init__(self):
        self.entry_gate = Servo("Barrière entrée (MG90S)")
        self.exit_gate = Servo("Barrière sortie (SG90)")
        self.fan = Fan()
        self.display = TM1637()
        self.buzzer = Buzzer()
        self.traffic_light = "green"        # green / orange / red
        self.place_leds = ["green"] * 4     # green / red
        self.place_blink = [False] * 4      # clignote si voiture mal garée
        self.lamps_on = False

    def update(self, dt):
        self.entry_gate.update(dt)
        self.exit_gate.update(dt)
        self.fan.update(dt)

    def shift_register_byte(self):
        """Octet envoyé au 74HC595 (3 broches de l'Uno pour 8 sorties).

        Q0-Q3 : LED des places (1 = vert, 0 = rouge) ; Q4-Q6 : feu vert/orange/rouge ; Q7 : éclairage.
        """
        b = 0
        for i, c in enumerate(self.place_leds):
            if c == "green":
                b |= 1 << i
        b |= {"green": 1 << 4, "orange": 1 << 5, "red": 1 << 6}[self.traffic_light]
        if self.lamps_on:
            b |= 1 << 7
        return b
