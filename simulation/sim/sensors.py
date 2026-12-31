"""Capteurs simulés : chacun lit le monde et renvoie ce que le vrai module renverrait.

Les valeurs sont dans les mêmes unités que sur la carte (cm, état logique, ADC 0-1023),
pour que la logique de l'Uno (edge.py) soit la même que dans le firmware.
"""
from . import config as C


class HCSR04:
    """Ultrasons au-dessus de la zone d'arrêt devant la barrière d'entrée (distance vers le sol)."""

    def __init__(self, rng):
        self.rng = rng
        self.value = C.HCSR04_HEIGHT_CM

    def read(self, world):
        x0, x1 = C.HCSR04_ZONE
        top = 0.0
        for car in world.cars:
            r = car.rect()
            if car.horizontal and r[2] > x0 and r[0] < x1 and abs(car.y - C.LANE_Y) < C.LANE_HALF:
                top = max(top, C.CAR_HEIGHT_CM)
        for p in world.peds:
            if x0 <= p.x <= x1 and abs(p.y - C.LANE_Y) < C.LANE_HALF + 4:
                top = max(top, C.PED_HEIGHT_CM)
        self.value = C.HCSR04_HEIGHT_CM - top + self.rng.gauss(0, C.HCSR04_NOISE_CM)
        return self.value


class IRObstacle:
    """Module IR détecteur d'obstacle : faisceau en travers de la voie de sortie."""

    def __init__(self):
        self.value = False

    def read(self, world):
        self.value = any(c.horizontal and c.rect()[0] <= C.IR_X <= c.rect()[2] and abs(c.y - C.LANE_Y) < C.LANE_HALF
                         for c in world.cars)
        return self.value


class PIR:
    """PIR HC-SR501 : détecte un humain dans sa zone, sortie maintenue ~2 s (réglage du module)."""

    HOLD_S = 2.0

    def __init__(self):
        self.value = False
        self._last_seen = -99.0

    def read(self, world):
        x, y, w, h = C.PIR_ZONE
        if any(x <= p.x <= x + w and y <= p.y <= y + h for p in world.peds):
            self._last_seen = world.t
        self.value = (world.t - self._last_seen) <= self.HOLD_S
        return self.value


class LDR:
    """Photorésistance en pont diviseur : ADC élevé = lumineux.

    Elle est placée à l'écart des lampes : sinon l'éclairage qu'elle commande
    la ferait croire qu'il fait jour (oscillation allumé / éteint).
    """

    def __init__(self, rng):
        self.rng = rng
        self.value = 900

    def read(self, world):
        self.value = int(max(0, min(1023, 70 + 880 * world.ambient() + self.rng.gauss(0, 6))))
        return self.value


class MQ2:
    """Capteur de fumée MQ-2 : réponse lente (constante de temps), sortie analogique 0-1023."""

    def __init__(self, rng):
        self.rng = rng
        self.filtered = float(C.MQ2_BASE_ADC)
        self.value = C.MQ2_BASE_ADC
        self.crossed_at = None        # instant précis où le seuil d'alarme a été franchi

    def read(self, world, dt):
        target = C.MQ2_BASE_ADC + C.MQ2_GAIN_ADC * world.smoke
        self.filtered += (target - self.filtered) * min(1.0, dt / C.MQ2_TAU_S)
        before = self.value
        self.value = int(max(0, min(1023, self.filtered + self.rng.gauss(0, 3))))
        if before < C.MQ2_ALARM_ON <= self.value:
            # interpolation : moment du franchissement du seuil entre deux lectures
            frac = (C.MQ2_ALARM_ON - before) / max(1e-9, self.value - before)
            self.crossed_at = world.t - dt + frac * dt
        return self.value


class SensorSet:
    def __init__(self, rng):
        self.hcsr04 = HCSR04(rng)
        self.ir = IRObstacle()
        self.pir = PIR()
        self.ldr = LDR(rng)
        self.mq2 = MQ2(rng)

    def read_all(self, world, dt):
        return {
            "hcsr04_cm": self.hcsr04.read(world),
            "ir_blocked": self.ir.read(world),
            "pir": self.pir.read(world),
            "ldr": self.ldr.read(world),
            "mq2": self.mq2.read(world, dt),
        }
