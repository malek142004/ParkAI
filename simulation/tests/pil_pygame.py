"""Imitation minimale de pygame, dessinée avec PIL (pour tester l'affichage sans écran).

Utilisée uniquement par tests/preview.py : le vrai programme utilise le vrai pygame.
"""
import sys
import types

from PIL import Image, ImageDraw, ImageFont

SRCALPHA = 65536
QUIT, KEYDOWN = 256, 768
_keys = "v m q p o f n g a d r SPACE ESCAPE PLUS MINUS EQUALS KP_PLUS KP_MINUS".split()
_consts = {f"K_{k}": 1000 + i for i, k in enumerate(_keys)}


class Rect:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.width, self.height = int(x), int(y), int(w), int(h)

    left = property(lambda s: s.x)
    top = property(lambda s: s.y)
    right = property(lambda s: s.x + s.width)
    bottom = property(lambda s: s.y + s.height)
    center = property(lambda s: (s.x + s.width // 2, s.y + s.height // 2))
    centerx = property(lambda s: s.x + s.width // 2)


def _box(rect):
    if isinstance(rect, Rect):
        x, y, w, h = rect.x, rect.y, rect.width, rect.height
    else:
        x, y, w, h = rect
    return [int(x), int(y), int(x + w) - 1, int(y + h) - 1]


def _col(c):
    c = tuple(int(v) for v in c)
    return c if len(c) == 4 else c + (255,)


class Surface:
    def __init__(self, size, flags=0):
        self.img = Image.new("RGBA", (int(size[0]), int(size[1])), (0, 0, 0, 0 if flags & SRCALPHA else 255))
        self.alpha = bool(flags & SRCALPHA)

    def get_width(self):
        return self.img.width

    def get_height(self):
        return self.img.height

    def fill(self, color):
        self.img.paste(_col(color), [0, 0, self.img.width, self.img.height])

    def blit(self, src, pos):
        x, y = int(pos[0]), int(pos[1])
        layer = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        layer.paste(src.img, (x, y))
        self.img = Image.alpha_composite(self.img, layer)


def _draw(surf):
    return ImageDraw.Draw(surf.img)


def _rect(surf, color, rect, width=0, border_radius=0):
    b = _box(rect)
    if b[2] < b[0] or b[3] < b[1]:
        return
    d = _draw(surf)
    if border_radius:
        d.rounded_rectangle(b, radius=border_radius, fill=None if width else _col(color),
                            outline=_col(color) if width else None, width=width or 1)
    else:
        d.rectangle(b, fill=None if width else _col(color), outline=_col(color) if width else None, width=width or 1)


def _circle(surf, color, center, radius, width=0):
    x, y, r = center[0], center[1], radius
    b = [x - r, y - r, x + r, y + r]
    d = _draw(surf)
    if width:
        d.ellipse(b, outline=_col(color), width=width)
    else:
        d.ellipse(b, fill=_col(color))


def _line(surf, color, p0, p1, width=1):
    _draw(surf).line([tuple(p0), tuple(p1)], fill=_col(color), width=int(width))


def _lines(surf, color, closed, points, width=1):
    pts = [tuple(p) for p in points]
    if closed:
        pts.append(pts[0])
    _draw(surf).line(pts, fill=_col(color), width=int(width))


def _polygon(surf, color, points, width=0):
    d = _draw(surf)
    if width:
        d.polygon([tuple(p) for p in points], outline=_col(color))
    else:
        d.polygon([tuple(p) for p in points], fill=_col(color))


class Font:
    FILES = {
        (False, False): "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        (True, False): "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        (False, True): "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        (True, True): "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    }

    def __init__(self, names, size, bold=False):
        mono = "mono" in names
        self.font = ImageFont.truetype(self.FILES[(bold, mono)], size)

    def size(self, text):
        l, t, r, b = self.font.getbbox(text or " ")
        return int(r), int(self.font.size * 1.2)

    def render(self, text, aa, color):
        w, h = self.size(text)
        s = Surface((max(1, w), h), SRCALPHA)
        ImageDraw.Draw(s.img).text((0, 0), text, font=self.font, fill=_col(color))
        return s


class _Clock:
    def tick(self, fps=0):
        return 0


def install():
    pg = types.ModuleType("pygame")
    pg.SRCALPHA, pg.QUIT, pg.KEYDOWN, pg.Rect, pg.Surface = SRCALPHA, QUIT, KEYDOWN, Rect, Surface
    for k, v in _consts.items():
        setattr(pg, k, v)
    pg.init = lambda: None
    pg.quit = lambda: None
    pg.draw = types.SimpleNamespace(rect=_rect, circle=_circle, line=_line, lines=_lines, polygon=_polygon)
    pg.font = types.SimpleNamespace(SysFont=Font)
    pg.time = types.SimpleNamespace(Clock=_Clock)
    pg.event = types.SimpleNamespace(get=lambda: [])
    def frombytes(data, size, mode):
        s = Surface(size)
        s.img = Image.frombytes(mode, size, data).convert("RGBA")
        return s

    def scale(surf, size):
        s = Surface(size)
        s.img = surf.img.resize(tuple(size), Image.NEAREST)
        return s

    pg.image = types.SimpleNamespace(save=lambda surf, path: surf.img.convert("RGB").save(path), frombytes=frombytes)
    pg.transform = types.SimpleNamespace(scale=scale)
    screen = {}

    def set_mode(size):
        screen["s"] = Surface(size)
        return screen["s"]

    pg.display = types.SimpleNamespace(set_mode=set_mode, set_caption=lambda t: None, flip=lambda: None)
    sys.modules["pygame"] = pg
    return pg
