"""Le monde physique simulé : voitures, piétons, objet posé, fumée, jour/nuit.

Ce module ne connaît ni pygame ni la logique de l'Uno : il calcule seulement ce
qui se passe « vraiment » dans le parking (la vérité terrain). Les capteurs
lisent ce monde, et les actionneurs (barrières, ventilateur) agissent dessus.
"""
import math
import random

from . import config as C


def place_center_x(i):
    return C.PLACES_X[i] + C.PLACE_W / 2


PLACE_CENTER_Y = (C.PLACE_TOP + C.PLACE_BOTTOM) / 2


class Car:
    _next_id = 1

    def __init__(self, misparked=False, park_time=None, color=(70, 120, 200)):
        self.id = Car._next_id
        Car._next_id += 1
        self.x = -C.CAR_LEN               # arrive par la gauche
        self.y = C.LANE_Y
        self.horizontal = True
        self.state = "APPROACH"
        self.misparked = misparked
        self.park_time = park_time
        self.park_left = None
        self.target_place = None
        self.target_x = None
        self.wait = 0.0
        self.color = color
        self.length = C.CAR_LEN          # le générateur de données fait varier la taille
        self.width = C.CAR_WID
        self.done = False

    # rectangle occupé (x0, y0, x1, y1)
    def rect(self):
        L, W = self.length, self.width
        if self.horizontal:
            return (self.x - L / 2, self.y - W / 2, self.x + L / 2, self.y + W / 2)
        return (self.x - W / 2, self.y - L / 2, self.x + W / 2, self.y + L / 2)


class Pedestrian:
    _next_id = 1

    def __init__(self, path):
        self.id = Pedestrian._next_id
        Pedestrian._next_id += 1
        self.path = list(path)
        self.x, self.y = self.path.pop(0)
        self.done = False

    def update(self, dt):
        if not self.path:
            self.done = True
            return
        tx, ty = self.path[0]
        dx, dy = tx - self.x, ty - self.y
        d = math.hypot(dx, dy)
        step = C.PED_SPEED * dt
        if d <= step:
            self.x, self.y = tx, ty
            self.path.pop(0)
        else:
            self.x += dx / d * step
            self.y += dy / d * step


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h)


def place_rect(i):
    return (C.PLACES_X[i], C.PLACE_TOP, C.PLACES_X[i] + C.PLACE_W, C.PLACE_BOTTOM)


class World:
    def __init__(self, seed=42):
        self.rng = random.Random(seed)
        self.t = 0.0                                   # secondes réelles simulées
        self.clock_min = float(C.START_CLOCK_MIN)      # horloge du parking (minutes)
        self.clock_speed = C.SIM_MIN_PER_REAL_S
        self.cars = []
        self.peds = []
        self.objects = []                              # objets posés sur des places (classe AUTRE)
        self.profile = None                            # profil horaire d'occupation (CSV Birmingham), sinon courbe par défaut
        self.smoke_active = False
        self.smoke = 0.0                               # concentration 0..1
        self.smoke_pos = (500, 260)
        self.forced_night = False
        self.auto_traffic = False
        self.gt = ["L"] * 4                            # vérité terrain par place
        self.gt_changed_at = [0.0] * 4
        self.refused = 0
        self.events = []                               # événements du monde (pour le journal)

    # ------------------------------------------------------------ horloge et lumière
    @property
    def hour(self):
        return (self.clock_min / 60.0) % 24

    def clock_str(self):
        m = int(self.clock_min) % (24 * 60)
        return f"{m // 60:02d}:{m % 60:02d}"

    def ambient(self):
        """Lumière du jour entre 0 (nuit) et 1 (plein jour)."""
        if self.forced_night:
            return 0.05
        h = self.hour
        if 7 <= h < 18:
            return 1.0
        if 18 <= h < 19:
            return 1.0 - (h - 18)
        if 6 <= h < 7:
            return h - 6
        return 0.05

    def is_dark(self):
        return self.ambient() < 0.35

    # ------------------------------------------------------------ actions de l'utilisateur
    def spawn_car(self, misparked=False, park_time=None):
        palette = [(70, 120, 200), (200, 80, 70), (90, 160, 90), (220, 170, 60), (150, 100, 190), (60, 170, 170)]
        car = Car(misparked=misparked, park_time=park_time, color=self.rng.choice(palette))
        # place la nouvelle voiture derrière la dernière de la file
        queue = [c for c in self.cars if c.state in ("APPROACH", "WAIT_ENTRY")]
        if queue:
            car.x = min(c.x for c in queue) - C.CAR_LEN - 30
        self.cars.append(car)
        return car

    def spawn_pedestrian(self):
        # traverse la voie juste devant le capteur à ultrasons, puis longe le trottoir
        path = [(40, 330), (75, C.LANE_Y), (75, C.WALKWAY_Y), (C.WORLD_W + 30, C.WALKWAY_Y)]
        self.peds.append(Pedestrian(path))

    @property
    def object_place(self):
        return self.objects[0]["place"] if self.objects else None

    def has_object(self, i):
        return any(o["place"] == i for o in self.objects)

    def add_object(self, place, kind="carton", w=32, h=32, shade=150, dx=0.0, dy=0.0):
        self.objects.append({"place": place, "kind": kind, "w": w, "h": h, "shade": shade, "dx": dx, "dy": dy})

    def toggle_object(self):
        if self.objects:
            self.objects = []
            return None
        free = [i for i in range(4) if self.gt[i] == "L" and not self._reserved(i)]
        if free:
            self.add_object(self.rng.choice(free))
        return self.object_place

    def set_smoke(self, on):
        self.smoke_active = on
        if on:
            self.smoke_pos = (self.rng.uniform(260, 640), self.rng.uniform(220, 330))

    def force_leave(self):
        parked = [c for c in self.cars if c.state == "PARKED"]
        if parked:
            parked[0].park_left = 0.0
            return parked[0]
        return None

    # ------------------------------------------------------------ logique des conducteurs
    def _reserved(self, i):
        return any(c.target_place == i and c.state in ("TO_PLACE", "TURN_IN") for c in self.cars) or \
            any(c.target_place is not None and c.misparked and c.target_place + 1 == i
                and c.state in ("TO_PLACE", "TURN_IN") for c in self.cars)

    def _choose_place(self, car):
        candidates = []
        for i in range(4):
            if car.misparked:
                if i < 3 and all(self.gt[j] == "L" and not self._reserved(j) and not self.has_object(j) for j in (i, i + 1)):
                    candidates.append(i)
            elif self.gt[i] == "L" and not self._reserved(i) and not self.has_object(i):
                candidates.append(i)
        if not candidates:
            return None
        return candidates[0]

    def _blocked_ahead(self, car, gap=22):
        """Vrai si une autre voiture est juste devant sur la même voie."""
        if not car.horizontal:
            return False
        for o in self.cars:
            if o is car or not o.horizontal or abs(o.y - car.y) > 5:
                continue
            if 0 < o.x - car.x < C.CAR_LEN + gap:
                return True
        for p in self.peds:   # on ne roule pas sur un piéton
            if abs(p.y - car.y) < C.LANE_HALF and 0 < p.x - car.x < C.CAR_LEN / 2 + 25:
                return True
        return False

    def _drive_to(self, car, tx, dt):
        """Avance (jamais en marche arrière) vers tx. Renvoie True une fois arrivé."""
        if car.x >= tx:
            return True
        if self._blocked_ahead(car):
            return False
        step = C.CAR_SPEED * dt
        if tx - car.x <= step:
            car.x = tx
            return True
        car.x += step
        return False

    def _update_car(self, car, dt, act):
        gate = act.entry_gate.angle
        entry_open = gate >= C.GATE_PASSABLE_DEG
        exit_open = act.exit_gate.angle >= C.GATE_PASSABLE_DEG
        zone_start = C.HCSR04_ZONE[0]
        entry_stop = C.ENTRY_GATE_X - 14 - C.CAR_LEN / 2
        outside_zone_stop = zone_start - 12 - C.CAR_LEN / 2
        exit_stop = C.EXIT_GATE_X - 14 - C.CAR_LEN / 2
        front = car.x + C.CAR_LEN / 2

        if car.state == "APPROACH":
            # Une voiture n'entre dans la zone du capteur que barrière fermée :
            # une ouverture de barrière = une voiture (pas de « collage » derrière la précédente).
            if front > zone_start:
                target = entry_stop
            else:
                target = entry_stop if gate < 5 else outside_zone_stop
            was_outside = front <= zone_start
            arrived = self._drive_to(car, target, dt)
            if was_outside and car.x + C.CAR_LEN / 2 > zone_start:
                car.entered_closed = gate < 5
            if arrived and target == entry_stop:
                car.state = "WAIT_ENTRY"
                car.wait = 0.0
        elif car.state == "WAIT_ENTRY":
            if gate < 5:
                car.entered_closed = True
            if entry_open and getattr(car, "entered_closed", False):
                car.state = "GO_IN"
            else:
                car.wait += dt
                if car.wait > C.CAR_WAIT_FULL_S:
                    car.state = "REFUSED"
                    self.refused += 1
                    self.events.append((self.t, "Monde", f"Voiture {car.id} refusée, elle repart"))
        elif car.state == "GO_IN":
            self._drive_to(car, C.ENTRY_GATE_X + C.CAR_LEN, dt)
            if car.x - C.CAR_LEN / 2 > C.ENTRY_GATE_X:
                car.state = "INSIDE"
        elif car.state == "REFUSED":
            car.x -= C.CAR_SPEED * dt
            if car.x < -C.CAR_LEN:
                car.done = True
        elif car.state == "INSIDE":
            place = self._choose_place(car)
            car.target_place = place
            if place is None:   # plus de place réelle : la voiture traverse et ressort
                car.state = "TO_EXIT"
            else:
                offset = C.PLACE_W / 2 if car.misparked else 0
                car.target_x = place_center_x(place) + offset
                car.state = "TO_PLACE"
        elif car.state == "TO_PLACE":
            if self._drive_to(car, car.target_x, dt):
                car.horizontal = False
                car.state = "TURN_IN"
        elif car.state == "TURN_IN":
            step = C.CAR_SPEED * 0.6 * dt
            car.y = max(PLACE_CENTER_Y, car.y - step)
            if car.y <= PLACE_CENTER_Y:
                car.state = "PARKED"
                car.park_left = car.park_time
        elif car.state == "PARKED":
            if car.park_left is not None:
                car.park_left -= dt
                if car.park_left <= 0:
                    car.state = "LEAVE_OUT"
        elif car.state == "LEAVE_OUT":
            # attend que l'allée soit libre avant de sortir de la place
            for o in self.cars:
                if o is not car and o.horizontal and abs(o.y - C.LANE_Y) < 5 and abs(o.x - car.x) < C.CAR_LEN + 10:
                    return
            step = C.CAR_SPEED * 0.6 * dt
            car.y = min(C.LANE_Y, car.y + step)
            if car.y >= C.LANE_Y:
                car.horizontal = True
                car.target_place = None
                car.state = "TO_EXIT"
        elif car.state == "TO_EXIT":
            if exit_open:
                car.state = "EXITING"
            elif self._drive_to(car, exit_stop, dt):
                car.state = "WAIT_EXIT"
        elif car.state == "WAIT_EXIT":
            if exit_open:
                car.state = "EXITING"
        elif car.state == "EXITING":
            if not self._blocked_ahead(car):
                car.x += C.CAR_SPEED * dt
            if car.x > C.WORLD_W + C.CAR_LEN:
                car.done = True

    # ------------------------------------------------------------ vérité terrain
    def _ground_truth(self):
        gt = []
        for i in range(4):
            pr = place_rect(i)
            state = "L"
            for car in self.cars:
                if car.state not in ("TURN_IN", "PARKED", "LEAVE_OUT"):
                    continue
                r = car.rect()
                area = car.length * car.width
                if _overlap(pr, r) > 0.3 * area:
                    state = "M" if car.misparked else "V"
                elif car.misparked and _overlap(pr, r) > 0.2 * area:
                    state = "M"
            if state == "L":
                if self.has_object(i):
                    state = "A"
                elif any(pr[0] <= p.x <= pr[2] and pr[1] <= p.y <= pr[3] for p in self.peds):
                    state = "A"
            gt.append(state)
        return gt

    # ------------------------------------------------------------ pas de simulation
    def update(self, dt, act):
        self.t += dt
        self.clock_min += dt * self.clock_speed
        for car in self.cars:
            self._update_car(car, dt, act)
        self.cars = [c for c in self.cars if not c.done]
        for p in self.peds:
            p.update(dt)
        self.peds = [p for p in self.peds if not p.done]

        # fumée : monte si la source est active, baisse naturellement, beaucoup plus vite avec le ventilateur
        if self.smoke_active:
            self.smoke = min(1.0, self.smoke + 0.22 * dt)
        decay = 0.03 + (0.35 if act.fan.on else 0.0)
        if not self.smoke_active or act.fan.on:
            self.smoke = max(0.0, self.smoke - decay * dt * (0.4 if self.smoke_active else 1.0))

        gt = self._ground_truth()
        for i in range(4):
            if gt[i] != self.gt[i]:
                self.gt_changed_at[i] = self.t
        self.gt = gt

        if self.auto_traffic:
            self._auto_traffic(dt)

    def load_profile_csv(self, path):
        """Profil d'occupation moyen par demi-heure exporté par le notebook de régression.

        CSV « heure;occupation » (ex. 8.0;0.42), heure décimale, occupation 0..1.
        """
        pts = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.strip().replace(",", ";").split(";")
                try:
                    pts.append((float(parts[0]), float(parts[1])))
                except (ValueError, IndexError):
                    continue          # en-tête ou ligne vide
        if len(pts) < 2:
            raise ValueError(f"Profil vide ou illisible : {path}")
        self.profile = sorted(pts)

    def target_occupancy(self):
        """Occupation visée à l'heure actuelle (0..1)."""
        h = self.hour
        if self.profile:
            pts = self.profile
            if h <= pts[0][0] or h >= pts[-1][0]:
                return 0.08       # parking presque vide hors des heures du profil
            for (h0, o0), (h1, o1) in zip(pts, pts[1:]):
                if h0 <= h <= h1:
                    return o0 + (o1 - o0) * (h - h0) / max(1e-9, h1 - h0)
        morning = math.exp(-((h - 9.0) ** 2) / 2.0)
        noon = 0.8 * math.exp(-((h - 13.0) ** 2) / 3.0)
        evening = 0.6 * math.exp(-((h - 17.5) ** 2) / 2.0)
        return min(0.95, 0.05 + 0.9 * max(morning, noon, evening))

    def occupancy(self):
        return sum(1 for g in self.gt if g != "L") / 4.0

    def _auto_traffic(self, dt):
        """Arrivées et départs réglés pour que l'occupation suive le profil horaire."""
        target = self.target_occupancy()
        occ = self.occupancy()
        waiting = sum(1 for c in self.cars if c.state in ("APPROACH", "WAIT_ENTRY", "GO_IN", "INSIDE", "TO_PLACE"))
        arrive_rate = (0.01 + 0.25 * max(0.0, target - occ)) * self.clock_speed
        if waiting < 2 and self.rng.random() < arrive_rate * dt:
            self.spawn_car(misparked=self.rng.random() < 0.06)
        leave_rate = (0.006 + 0.06 * max(0.0, occ - target)) * self.clock_speed
        for car in self.cars:
            if car.state == "PARKED" and self.rng.random() < leave_rate * dt:
                car.park_left = 0.0
        if self.rng.random() < 0.006 * dt and not self.peds:
            self.spawn_pedestrian()
