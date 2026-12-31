"""Génère des captures PNG de la simulation sans écran (avec l'imitation PIL de pygame).

python tests/preview.py   ->  captures dans preview/
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import pil_pygame  # noqa: E402

pg = pil_pygame.install()

from sim import config as C           # noqa: E402
from sim.render import Renderer       # noqa: E402
from sim.scenarios import DemoRunner  # noqa: E402
from sim.simulation import Simulation  # noqa: E402

OUT = os.path.join(ROOT, "preview")
os.makedirs(OUT, exist_ok=True)

screen = pg.display.set_mode((C.WORLD_W + C.PANEL_W, C.WORLD_H))
sim = Simulation(seed=42)
renderer = Renderer(screen)
demo = DemoRunner()
demo.start(sim)

shots = {6.5: "1_entree", 24.0: "2_pieton", 38.0: "3_mal_garee", 47.0: "4_nuit", 62.0: "5_fog_panne", 74.0: "6_fumee"}
t_next = sorted(shots)
while t_next:
    sim.step(C.DT)
    demo.update(sim)
    if sim.now >= t_next[0]:
        blink = True
        renderer.draw_world(sim, blink)
        renderer.draw_panel(sim)
        renderer.draw_overlay(sim, demo, False)
        path = os.path.join(OUT, f"{shots[t_next[0]]}.png")
        pg.image.save(screen, path)
        print("capture", path)
        t_next.pop(0)
