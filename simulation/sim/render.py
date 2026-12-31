"""Affichage Pygame : vue du parking (gauche) et tableau de bord (droite)."""
import math

import pygame

from . import config as C
from .world import PLACE_CENTER_Y, place_rect

# couleurs
ASPHALT = (54, 57, 64)
LANE = (70, 74, 82)
LINE = (225, 225, 225)
WALK = (120, 124, 130)
PANEL_BG = (24, 28, 36)
TXT = (230, 232, 236)
DIM = (150, 156, 168)
ACCENT = (240, 140, 60)
BLUE = (90, 160, 240)
OK = (90, 200, 120)
KO = (235, 85, 85)
YELLOW = (245, 205, 70)
LED = {"green": (60, 220, 90), "red": (235, 60, 60), "orange": (245, 165, 40)}


def pil_to_surface(img, size):
    """Image PIL -> surface pygame agrandie (pixels nets, pour voir ce que voit le modèle)."""
    rgb = img.convert("RGB")
    frombytes = getattr(pygame.image, "frombytes", None) or pygame.image.fromstring
    return pygame.transform.scale(frombytes(rgb.tobytes(), rgb.size, "RGB"), size)


class Renderer:
    def __init__(self, screen):
        self.screen = screen
        self._thumb_frame = -1
        self._thumbs = []
        self.world_surf = pygame.Surface((C.WORLD_W, C.WORLD_H))
        self.night = pygame.Surface((C.WORLD_W, C.WORLD_H), pygame.SRCALPHA)
        self.fx = pygame.Surface((C.WORLD_W, C.WORLD_H), pygame.SRCALPHA)
        names = "segoeui,dejavusans,arial,helvetica,liberationsans"
        self.f_small = pygame.font.SysFont(names, 11)
        self.f = pygame.font.SysFont(names, 13)
        self.f_bold = pygame.font.SysFont(names, 13, bold=True)
        self.f_title = pygame.font.SysFont(names, 15, bold=True)
        self.f_big = pygame.font.SysFont(names, 17, bold=True)
        self.f_seg = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace", 22, bold=True)

    # ------------------------------------------------------------------ outils
    def text(self, surf, s, pos, font=None, color=TXT, center=False, right=False):
        img = (font or self.f).render(s, True, color)
        x, y = pos
        if center:
            x -= img.get_width() // 2
        elif right:
            x -= img.get_width()
        surf.blit(img, (int(x), int(y)))
        return img.get_width()

    # ------------------------------------------------------------------ monde
    def draw_world(self, sim, blink):
        w, a, r = sim.world, sim.act, sim.readings
        s = self.world_surf
        s.fill(ASPHALT)

        # voie d'entrée / allée / sortie
        pygame.draw.rect(s, LANE, (0, C.LANE_Y - C.LANE_HALF, C.WORLD_W, 2 * C.LANE_HALF))
        for x in range(0, C.WORLD_W, 40):
            pygame.draw.line(s, (150, 150, 150), (x, C.LANE_Y), (x + 20, C.LANE_Y), 1)
        pygame.draw.rect(s, WALK, (0, C.WALKWAY_Y - 14, C.WORLD_W, 28))
        self.text(s, "trottoir", (8, C.WALKWAY_Y - 7), self.f_small, (40, 40, 40))
        self.text(s, "ENTRÉE →", (8, C.LANE_Y - C.LANE_HALF - 18), self.f_small, DIM)
        self.text(s, "→ SORTIE", (C.WORLD_W - 70, C.LANE_Y - C.LANE_HALF - 18), self.f_small, DIM)

        # places + LED
        for i in range(4):
            x0, y0, x1, y1 = place_rect(i)
            pygame.draw.rect(s, LINE, (x0, y0, x1 - x0, y1 - y0), 2)
            self.text(s, f"P{i + 1}", ((x0 + x1) // 2, y1 - 18), self.f_small, DIM, center=True)
            color = LED[a.place_leds[i]]
            if a.place_blink[i] and blink:
                color = (60, 30, 30)
            pygame.draw.circle(s, color, ((x0 + x1) // 2, y0 - 12), 7)
            pygame.draw.circle(s, (20, 20, 20), ((x0 + x1) // 2, y0 - 12), 7, 1)
        for ob in w.objects:
            x0, _, x1, _ = place_rect(ob["place"])
            cx, cy = (x0 + x1) / 2 + ob["dx"], PLACE_CENTER_Y + ob["dy"]
            pygame.draw.rect(s, (160, 115, 60), (cx - ob["w"] / 2, cy - ob["h"] / 2, ob["w"], ob["h"]), border_radius=3)
            self.text(s, ob["kind"], (cx, cy + ob["h"] / 2 + 2), self.f_small, (200, 170, 120), center=True)

        # zone du PIR
        px, py, pw, ph = C.PIR_ZONE
        zone_col = (240, 140, 60, 50) if r.get("pir") else (240, 140, 60, 18)
        self.fx.fill((0, 0, 0, 0))
        pygame.draw.rect(self.fx, zone_col, (px, py, pw, ph), border_radius=8)

        # cône du HC-SR04 (au-dessus de la zone d'arrêt)
        hx, hy = C.HCSR04_POS
        present = r.get("hcsr04_cm", 99) < C.HCSR04_DETECT_CM
        cone = (255, 170, 60, 80) if present else (90, 200, 240, 40)
        z0, z1 = C.HCSR04_ZONE
        pygame.draw.polygon(self.fx, cone, [(hx - 6, hy), (hx + 6, hy), (z1, C.LANE_Y + C.LANE_HALF), (z0, C.LANE_Y + C.LANE_HALF)])

        # caméra et son champ de vision
        cx, cy = C.CAMERA_POS
        pygame.draw.polygon(self.fx, (120, 180, 255, 22), [(cx, cy), (C.PLACES_X[0] - 5, C.PLACE_BOTTOM + 5),
                                                         (C.PLACES_X[-1] + C.PLACE_W + 5, C.PLACE_BOTTOM + 5)])
        s.blit(self.fx, (0, 0))

        # barrières
        self._gate(s, C.ENTRY_GATE_X, a.entry_gate.angle, "MG90S")
        self._gate(s, C.EXIT_GATE_X, a.exit_gate.angle, "SG90")

        # faisceau IR de sortie
        top, bot = C.LANE_Y - C.LANE_HALF - 4, C.LANE_Y + C.LANE_HALF + 4
        pygame.draw.line(s, (255, 60, 60) if r.get("ir_blocked") else (120, 60, 60), (C.IR_X, top), (C.IR_X, bot), 2)
        pygame.draw.circle(s, (220, 60, 60), (C.IR_X, top), 4)
        pygame.draw.circle(s, (220, 60, 60), (C.IR_X, bot), 4)
        self.text(s, "IR", (C.IR_X + 5, bot + 2), self.f_small, DIM)

        # voitures
        for car in w.cars:
            x0, y0, x1, y1 = car.rect()
            rect = pygame.Rect(int(x0), int(y0), int(x1 - x0), int(y1 - y0))
            pygame.draw.rect(s, car.color, rect, border_radius=6)
            pygame.draw.rect(s, (20, 20, 20), rect, 1, border_radius=6)
            if car.horizontal:
                pygame.draw.rect(s, (190, 220, 240), (rect.right - 18, rect.top + 5, 8, rect.height - 10), border_radius=2)
            else:
                pygame.draw.rect(s, (190, 220, 240), (rect.left + 5, rect.top + 10, rect.width - 10, 8), border_radius=2)
            self.text(s, str(car.id), rect.center, self.f_small, (255, 255, 255), center=True)

        # piétons
        for p in w.peds:
            pygame.draw.circle(s, (250, 220, 170), (int(p.x), int(p.y) - 7), 5)
            pygame.draw.rect(s, (60, 140, 220), (int(p.x) - 5, int(p.y) - 2, 10, 12), border_radius=3)

        # fumée
        if w.smoke > 0.02:
            self.fx.fill((0, 0, 0, 0))
            sx, sy = w.smoke_pos
            for k in range(7):
                ang = k * 0.9 + w.t * 0.4
                rad = 30 + 140 * w.smoke * (0.6 + 0.4 * math.sin(k + w.t))
                pos = (int(sx + 50 * w.smoke * math.cos(ang)), int(sy + 40 * w.smoke * math.sin(ang)))
                pygame.draw.circle(self.fx, (170, 170, 175, int(70 * w.smoke)), pos, int(rad))
            s.blit(self.fx, (0, 0))

        # composants fixes
        self._camera(s)
        self._ldr(s, r.get("ldr", 0))
        self._mq2(s, r.get("mq2", 0), sim.uno.alarm)
        self._fan(s, a.fan)
        self._lamps(s, a.lamps_on)
        self._traffic_light(s, a.traffic_light)
        self._tm1637(s, a.display.text)
        self.text(s, "HC-SR04", (hx - 20, hy - 15), self.f_small, DIM)
        pygame.draw.rect(s, (40, 110, 170), (hx - 9, hy - 3, 18, 7), border_radius=2)
        self.text(s, "PIR", (px + 6, py + 4), self.f_small, ACCENT if r.get("pir") else DIM)
        if a.buzzer.is_on(w.t) and blink:
            pygame.draw.circle(s, YELLOW, (150, 268), 13)
            self.text(s, "BIP", (150, 262), self.f_small, (40, 30, 0), center=True)

        # nuit
        amb = w.ambient()
        if amb < 0.98:
            alpha = int(190 * (1 - amb))
            self.night.fill((5, 10, 30, alpha))
            if a.lamps_on:
                for lx, ly in C.LAMPS:
                    for rad, f in ((150, 0.55), (100, 0.3), (60, 0.1)):
                        pygame.draw.circle(self.night, (5, 10, 30, int(alpha * f)), (lx, ly), rad)
            s.blit(self.night, (0, 0))

        # alarme : cadre rouge clignotant
        if sim.uno.alarm and blink:
            pygame.draw.rect(s, KO, (0, 0, C.WORLD_W, C.WORLD_H), 6)

        self.screen.blit(s, (0, 0))

    def _gate(self, s, x, angle, label):
        post = (x, C.LANE_Y - C.LANE_HALF - 8)
        a = math.radians(angle)
        length = 2 * C.LANE_HALF + 10
        end = (post[0] - length * math.sin(a), post[1] + length * math.cos(a))
        pygame.draw.line(s, (240, 240, 240), post, end, 6)
        for k in range(1, 6, 2):     # bandes rouges
            p0 = (post[0] + (end[0] - post[0]) * k / 6, post[1] + (end[1] - post[1]) * k / 6)
            p1 = (post[0] + (end[0] - post[0]) * (k + 1) / 6, post[1] + (end[1] - post[1]) * (k + 1) / 6)
            pygame.draw.line(s, (220, 40, 40), p0, p1, 6)
        pygame.draw.circle(s, (30, 30, 30), post, 7)
        pygame.draw.circle(s, (200, 200, 200), post, 7, 2)
        self.text(s, label, (x + 8, post[1] - 18), self.f_small, DIM)

    def _camera(self, s):
        x, y = C.CAMERA_POS
        pygame.draw.rect(s, (30, 30, 34), (x - 16, y - 11, 32, 22), border_radius=4)
        pygame.draw.circle(s, (90, 150, 230), (x, y), 7)
        self.text(s, "ESP32-CAM", (x, y - 26), self.f_small, DIM, center=True)

    def _ldr(self, s, value):
        x, y = C.LDR_POS
        pygame.draw.circle(s, (200, 160, 60), (x, y), 7)
        self.text(s, f"LDR {value}", (x, y + 10), self.f_small, DIM, center=True)

    def _mq2(self, s, value, alarm):
        x, y = C.MQ2_POS
        pygame.draw.circle(s, (120, 120, 130), (x, y), 10)
        pygame.draw.circle(s, (60, 60, 60), (x, y), 6)
        self.text(s, "MQ-2", (x, y - 26), self.f_small, DIM, center=True)
        h = int(40 * min(1.0, value / 1023))
        pygame.draw.rect(s, (40, 40, 40), (x + 16, y - 20, 8, 40))
        pygame.draw.rect(s, KO if alarm else OK, (x + 16, y + 20 - h, 8, h))

    def _fan(self, s, fan):
        x, y = C.FAN_POS
        pygame.draw.circle(s, (35, 38, 44), (x, y), 22)
        pygame.draw.circle(s, (150, 150, 160), (x, y), 22, 2)
        for k in range(3):
            ang = math.radians(fan.rotor + k * 120)
            pygame.draw.line(s, OK if fan.on else (150, 150, 160), (x, y),
                             (x + 17 * math.cos(ang), y + 17 * math.sin(ang)), 5)
        self.text(s, "Ventilateur", (x, y + 26), self.f_small, OK if fan.on else DIM, center=True)

    def _lamps(self, s, on):
        for lx, ly in C.LAMPS:
            pygame.draw.circle(s, (255, 240, 170) if on else (90, 90, 80), (lx, ly), 6)

    def _traffic_light(self, s, state):
        x, y = C.TRAFFIC_LIGHT_POS
        pygame.draw.rect(s, (25, 25, 25), (x - 11, y - 30, 22, 60), border_radius=5)
        for k, c in enumerate(("red", "orange", "green")):
            col = LED[c] if state == c else tuple(v // 5 for v in LED[c])
            pygame.draw.circle(s, col, (x, y - 18 + 18 * k), 7)
        self.text(s, "Feu", (x, y + 32), self.f_small, DIM, center=True)

    def _tm1637(self, s, text):
        x, y = C.TM1637_POS
        pygame.draw.rect(s, (15, 15, 15), (x, y - 16, 64, 30), border_radius=4)
        self.text(s, text, (x + 32, y - 15), self.f_seg, (255, 50, 40), center=True)
        self.text(s, "TM1637", (x + 32, y + 16), self.f_small, DIM, center=True)

    # ------------------------------------------------------------------ légende et démo
    def draw_overlay(self, sim, demo, paused):
        s = self.screen
        if demo.caption:
            box = pygame.Rect(10, 10, C.WORLD_W - 20, 34)
            pygame.draw.rect(s, (15, 20, 30), box, border_radius=8)
            pygame.draw.rect(s, ACCENT, box, 2, border_radius=8)
            self.text(s, demo.caption, (box.x + 12, box.y + 8), self.f_big, TXT)
        keys = ["V voiture   M mal garée   Q une voiture part   P piéton   O carton   F fumée",
                "N nuit   G panne du Fog   A trafic auto   D démo   +/- horloge   Espace pause   R rapport   Échap quitter"]
        pygame.draw.rect(s, (15, 18, 24), (0, C.WORLD_H - 44, C.WORLD_W, 44))
        for k, line in enumerate(keys):
            self.text(s, line, (10, C.WORLD_H - 40 + 18 * k), self.f_small, DIM)
        fog_ok = sim.fog.online
        box = pygame.Rect(C.WORLD_W // 2 - 210, 586, 420, 46)
        pygame.draw.rect(s, (20, 26, 36), box, border_radius=8)
        pygame.draw.rect(s, OK if fog_ok else KO, box, 2, border_radius=8)
        self.text(s, "Edge  ↔  MQTT (Wi-Fi local)  ↔  Nœud Fog : " + ("EN LIGNE" if fog_ok else "HORS LIGNE"),
                  (box.centerx, box.y + 6), self.f_bold, OK if fog_ok else KO, center=True)
        pred = sim.fog.prediction
        sub = ("prévision +30 min : " + ("—" if pred is None else f"{pred:.0%}")) if fog_ok else \
            "l'Edge continue seul : barrières, places, alarme"
        self.text(s, sub, (box.centerx, box.y + 25), self.f_small, DIM, center=True)
        self._camera_view(sim, s)
        if paused:
            self.text(s, "PAUSE", (C.WORLD_W // 2, C.WORLD_H // 2 - 20), self.f_title, YELLOW, center=True)

    def _camera_view(self, sim, s):
        """Les 4 imagettes 32x32 que reçoit le modèle, avec sa réponse."""
        esp = sim.esp32
        if esp.last_crops is None:
            return
        if esp.frames != self._thumb_frame:
            self._thumbs = [pil_to_surface(c, (44, 44)) for c in esp.last_crops]
            self._thumb_frame = esp.frames
        box = pygame.Rect(10, 52, 214, 96)
        pygame.draw.rect(s, (15, 20, 30), box, border_radius=8)
        pygame.draw.rect(s, BLUE, box, 1, border_radius=8)
        self.text(s, "Vue ESP32-CAM → modèle (32×32)", (box.x + 8, box.y + 4), self.f_small, BLUE)
        for i, surf in enumerate(self._thumbs):
            x, y = box.x + 8 + i * 51, box.y + 22
            s.blit(surf, (x, y))
            label, conf = esp.last_pred[i]
            rejected = esp.rejected[i]
            col = YELLOW if rejected else (OK if label == sim.world.gt[i] else KO)
            self.text(s, f"{label} {conf:.0%}", (x + 22, y + 47), self.f_small, col, center=True)

    # ------------------------------------------------------------------ tableau de bord
    def draw_panel(self, sim):
        s = self.screen
        x0 = C.WORLD_W
        pygame.draw.rect(s, PANEL_BG, (x0, 0, C.PANEL_W, C.WORLD_H))
        w, a, r, uno, fog = sim.world, sim.act, sim.readings, sim.uno, sim.fog
        x = x0 + 14
        y = 10
        self.text(s, "ParkAI · simulation Edge + Fog", (x, y), self.f_title, ACCENT)
        self.text(s, f"{w.clock_str()}  {'nuit' if w.is_dark() else 'jour'}  ×{w.clock_speed:g}",
                  (x0 + C.PANEL_W - 14, y + 1), self.f_bold, TXT, right=True)
        y += 26

        def section(title):
            nonlocal y
            y += 4
            pygame.draw.line(s, (60, 66, 80), (x, y), (x0 + C.PANEL_W - 14, y))
            y += 4
            self.text(s, title, (x, y), self.f_bold, BLUE)
            y += 19

        def row(label, value, color=TXT, x_val=170):
            nonlocal y
            self.text(s, label, (x, y), self.f, DIM)
            self.text(s, value, (x + x_val, y), self.f, color)
            y += 17

        section("Capteurs (Arduino Uno)")
        hc = r.get("hcsr04_cm", 0)
        row("HC-SR04 (entrée)", f"{hc:5.1f} cm  " + ("objet présent" if hc < C.HCSR04_DETECT_CM else "vide"))
        row("IR (sortie)", "faisceau coupé" if r.get("ir_blocked") else "libre")
        row("PIR HC-SR501", "mouvement" if r.get("pir") else "rien", ACCENT if r.get("pir") else TXT)
        row("LDR (lumière)", f"{r.get('ldr', 0)}  " + ("sombre" if r.get("ldr", 999) < C.LDR_DARK_ADC else "clair"))
        mq = r.get("mq2", 0)
        row("MQ-2 (fumée)", f"{mq}  (alarme ≥ {C.MQ2_ALARM_ON})", KO if mq >= C.MQ2_ALARM_ON else TXT)

        esp = sim.esp32
        model = getattr(esp.classifier, "name", "modèle")
        section(f"ESP32-CAM · {model[:34]}")
        for label, dx in (("Place", 0), ("Réel", 60), ("Prédit", 160), ("Confiance", 270)):
            self.text(s, label, (x + dx, y), self.f_small, DIM)
        y += 15
        for i in range(4):
            gt = w.gt[i]
            pred, conf = sim.esp32.last_pred[i]
            col = TXT if pred == gt else KO
            self.text(s, f"P{i + 1}", (x, y), self.f)
            self.text(s, C.CLASS_NAMES[gt], (x + 60, y), self.f, DIM)
            self.text(s, C.CLASS_NAMES[pred], (x + 160, y), self.f, col)
            self.text(s, f"{conf:.0%}" + ("  rejet" if esp.rejected[i] else ""), (x + 270, y), self.f,
                      YELLOW if esp.rejected[i] else col)
            y += 16

        section("Uno → actionneurs")
        row("Barrières entrée / sortie", f"{a.entry_gate.angle:3.0f}° / {a.exit_gate.angle:3.0f}°")
        feu_fr = {"green": "vert", "orange": "orange", "red": "rouge"}[a.traffic_light]
        row("Feu · afficheur TM1637", f"{feu_fr}  ·  [{a.display.text.strip()}]", LED[a.traffic_light])
        row("Ventilateur · buzzer", f"{'MARCHE' if a.fan.on else 'arrêt'}  ·  {'BIP' if a.buzzer.is_on(w.t) else '—'}",
            KO if a.fan.on else TXT)
        if getattr(sim, "bridge", None) is None:      # ligne masquée en mode hybride (place du panneau Uno réel)
            row("Éclairage · 74HC595", f"{'allumé' if a.lamps_on else 'éteint'}  ·  0b{a.shift_register_byte():08b}")
        row("Entrées / sorties / refus", f"{uno.entries} / {uno.exits} / {uno.refusals}")

        section("Nœud Fog (PC du parking)")
        if fog.online:
            self.text(s, "EN LIGNE", (x + 300, y - 19), self.f_bold, OK)
        else:
            self.text(s, "HORS LIGNE", (x + 300, y - 19), self.f_bold, KO)
        occ = fog.history[-1][1] if fog.history else 0
        row("Occupation actuelle", f"{occ:.0%}")
        row("Prévision à +30 min", "—" if fog.prediction is None else f"{fog.prediction:.0%}" +
            ("  → feu orange" if fog.orange else ""), LED["orange"] if fog.orange else TXT)
        mae = fog.mae
        row("Erreur moyenne (O2)", "—" if mae is None else f"{mae * 100:.1f} pts  (cible ≤ 10)",
            TXT if mae is None else (OK if mae <= 0.10 else KO))
        self.text(s, f"modèle : {fog.predictor.name}", (x, y), self.f_small, DIM)
        y += 14
        # mini-graphe de l'historique d'occupation
        hist = fog.history[-120:]
        gx, gy, gw, gh = x, y + 2, C.PANEL_W - 28, 30
        pygame.draw.rect(s, (34, 38, 48), (gx, gy, gw, gh), border_radius=4)
        if len(hist) > 1:
            pts = [(gx + gw * k / (len(hist) - 1), gy + gh - 3 - (gh - 6) * o) for k, (_, o) in enumerate(hist)]
            pygame.draw.lines(s, BLUE, False, pts, 2)
        y += gh + 6

        br = getattr(sim, "bridge", None)
        if br is not None:
            st = br.status
            section(f"Uno réel (USB {br.name})")
            etat = "CONNECTÉ" if br.ready else ("RECONNEXION…" if not br.connected else "PAS DE RÉPONSE")
            self.text(s, etat, (x + 300, y - 19), self.f_bold, OK if br.ready else KO)
            feu_r = {"V": "vert", "J": "jaune", "R": "rouge", "A": "ALARME"}.get(st.get("feu"), "—")
            hc_r = st.get("hc", -1)
            row("Barrière · feu réels", f"{'ouverte' if st.get('b') else 'fermée'}  ·  {feu_r}",
                KO if st.get("al") else TXT)
            us = br.uno_us
            rtt = "—" if br.rtt_ms is None else f"{br.rtt_ms:.0f} ms"
            row("HC réel · calcul · USB",
                f"{'—' if hc_r == -1 else f'{hc_r:.0f} cm'}  ·  {us.get('ouverture', '—')} µs  ·  {rtt}")

        section("Délais mesurés (cibles du cahier, section C3)")
        self.text(s, "Chemin", (x, y), self.f_small, DIM)
        self.text(s, "moyen", (x + 190, y), self.f_small, DIM)
        self.text(s, "max", (x + 255, y), self.f_small, DIM)
        self.text(s, "cible", (x + 395, y), self.f_small, DIM, right=True)
        y += 15
        for path in C.TARGETS_S:
            st = sim.latency.stats(path)
            self.text(s, path, (x, y), self.f)
            if st:
                col = OK if st["ok"] else KO
                self.text(s, f"{st['mean'] * 1000:5.0f} ms", (x + 190, y), self.f)
                self.text(s, f"{st['max'] * 1000:5.0f} ms", (x + 255, y), self.f, col)
            else:
                self.text(s, "pas encore mesuré", (x + 190, y), self.f_small, DIM)
            self.text(s, f"{C.TARGETS_S[path] * 1000:.0f} ms", (x + 395, y), self.f_small, DIM, right=True)
            y += 16

        if br is not None:
            return                  # avec le vrai Uno, le journal reste dans le fichier CSV (logs/)
        section("Journal")
        for t, clock, src, txt in sim.log.lines[-4:]:
            line = f"{clock} {src}: {txt}"
            while self.f_small.size(line)[0] > C.PANEL_W - 28 and len(line) > 10:
                line = line[:-2]
            self.text(s, line, (x, y), self.f_small, KO if "ALARME" in txt else TXT)
            y += 14
