"""Caméra virtuelle : ce que « voit » l'ESP32-CAM au-dessus des 4 places.

Elle dessine la zone des places en niveaux de gris à partir de l'état du monde
(voitures, objets, piétons, lumière), ajoute les défauts d'une petite caméra
(bruit, flou, léger décalage) puis découpe chaque place en image 32x32 :
exactement l'entrée du CNN. N'utilise que Pillow (pas de pygame), pour servir
aussi bien au simulateur qu'au générateur de jeu de données.
"""
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import config as C
from .world import place_rect

# zone filmée (cm de la maquette = pixels)
REGION = (C.PLACES_X[0] - 12, C.PLACE_TOP - 12, C.PLACES_X[-1] + C.PLACE_W + 12, C.PLACE_BOTTOM + 12)
INPUT_SIZE = 32
CROP_MARGIN = 4


def _lum(rgb):
    r, g, b = rgb
    return int(0.299 * r + 0.587 * g + 0.114 * b)


def _shift(box, ox, oy):
    return [box[0] - ox, box[1] - oy, box[2] - ox, box[3] - oy]


def light_factor(world, lamps_on):
    """Lumière reçue par la scène : jour, nuit, lampes de l'allée."""
    amb = world.ambient()
    f = 0.12 + 0.88 * amb
    if lamps_on and amb < 0.5:
        f += 0.30
    return min(1.0, f)


def render(world, lamps_on, rng=None, jitter=True):
    """Image « vue de dessus » de la zone des places, en niveaux de gris (mode L)."""
    rng = rng or random.Random()
    x0, y0, x1, y1 = REGION
    w, h = x1 - x0, y1 - y0
    floor = rng.randint(62, 82) if jitter else 72
    img = Image.new("L", (w, h), floor)
    d = ImageDraw.Draw(img)

    # marquage au sol
    line = rng.randint(200, 235) if jitter else 220
    for i in range(4):
        d.rectangle(_shift(place_rect(i), x0, y0), outline=line, width=2)

    # objets posés (carton, sac, cône...) -> classe AUTRE
    for ob in world.objects:
        px0, _, px1, _ = place_rect(ob["place"])
        cx = (px0 + px1) / 2 + ob["dx"] - x0
        cy = (C.PLACE_TOP + C.PLACE_BOTTOM) / 2 + ob["dy"] - y0
        box = [cx - ob["w"] / 2, cy - ob["h"] / 2, cx + ob["w"] / 2, cy + ob["h"] / 2]
        if ob["kind"] == "cône":
            d.ellipse(box, fill=ob["shade"])
            d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=min(255, ob["shade"] + 60))
        else:
            d.rectangle([box[0] + 3, box[1] + 3, box[2] + 3, box[3] + 3], fill=max(0, floor - 30))   # ombre
            d.rectangle(box, fill=ob["shade"])
            d.line([box[0], (box[1] + box[3]) / 2, box[2], (box[1] + box[3]) / 2], fill=max(0, ob["shade"] - 40), width=2)

    # voitures (garées, en train d'entrer ou de sortir de la place)
    for car in world.cars:
        if car.state not in ("TURN_IN", "PARKED", "LEAVE_OUT"):
            continue
        r = _shift(car.rect(), x0, y0)
        body = _lum(car.color)
        d.rounded_rectangle([r[0] + 3, r[1] + 3, r[2] + 3, r[3] + 3], radius=5, fill=max(0, floor - 35))  # ombre
        d.rounded_rectangle(r, radius=5, fill=body)
        # pare-brise et toit
        if car.horizontal:
            d.rectangle([r[2] - 16, r[1] + 4, r[2] - 10, r[3] - 4], fill=min(255, body + 70))
        else:
            d.rectangle([r[0] + 4, r[1] + 9, r[2] - 4, r[1] + 16], fill=min(255, body + 70))
            d.rectangle([r[0] + 5, r[1] + 20, r[2] - 5, r[3] - 10], fill=max(0, body - 25))

    # piétons (figurines) posés sur une place
    for p in world.peds:
        if x0 <= p.x <= x1 and y0 <= p.y <= y1:
            cx, cy = p.x - x0, p.y - y0
            d.ellipse([cx - 5, cy - 12, cx + 5, cy - 2], fill=200)
            d.rectangle([cx - 6, cy - 2, cx + 6, cy + 10], fill=110)

    # éclairage
    f = light_factor(world, lamps_on)
    img = img.point(lambda v: int(v * f))

    # défauts d'une petite caméra : bruit (plus fort dans le noir) et flou
    if jitter:
        sigma = 4 + 14 * (1 - f)
        noise = Image.effect_noise((w, h), sigma)
        img = ImageChops.add(img, noise, scale=1.0, offset=-128)
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 1.1)))
    return img


def crops(img, rng=None, jitter=True):
    """Découpe les 4 places et les réduit en images 32x32 (entrée du CNN)."""
    rng = rng or random.Random()
    out = []
    x0, y0 = REGION[0], REGION[1]
    for i in range(4):
        b = place_rect(i)
        dx = rng.randint(-3, 3) if jitter else 0      # la caméra n'est jamais parfaitement fixe
        dy = rng.randint(-3, 3) if jitter else 0
        box = (b[0] - x0 - CROP_MARGIN + dx, b[1] - y0 - CROP_MARGIN + dy,
               b[2] - x0 + CROP_MARGIN + dx, b[3] - y0 + CROP_MARGIN + dy)
        out.append(img.crop(box).resize((INPUT_SIZE, INPUT_SIZE), Image.BILINEAR))
    return out


def capture(world, lamps_on, rng=None, jitter=True):
    """Une prise de vue : (image complète, [4 imagettes 32x32])."""
    rng = rng or random.Random()
    img = render(world, lamps_on, rng, jitter)
    return img, crops(img, rng, jitter)
