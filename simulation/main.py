"""ParkAI — simulateur Pygame (équipe FBAIs, 4IA1).

Lancer :  python main.py            (python main.py --demo pour la démo automatique)
Touches : voir le bas de la fenêtre ou le README.
"""
import argparse
import os
import sys

import pygame

from sim import config as C
from sim.metrics import write_latency_report
from sim.render import Renderer
from sim.scenarios import DemoRunner
from sim.simulation import Simulation


def parse_args():
    p = argparse.ArgumentParser(description="Simulateur ParkAI (Edge + Fog)")
    p.add_argument("--demo", action="store_true", help="lance la démo automatique au démarrage")
    p.add_argument("--auto", action="store_true", help="active le trafic automatique")
    p.add_argument("--seed", type=int, default=42, help="graine aléatoire (reproductibilité)")
    p.add_argument("--logs", default="logs", help="dossier des journaux CSV (vide pour désactiver)")
    p.add_argument("--cls-model", default=None, help="CNN des places : fichier .tflite (int8) du notebook")
    p.add_argument("--fog-model", default=None, help="modèle du Fog : .json (linéaire) ou .tflite (réseau)")
    p.add_argument("--profile", default=None, help="profil d'occupation par heure (CSV exporté par le notebook)")
    p.add_argument("--uno", default=None,
                   help="port série du vrai Arduino Uno (ex. COM13 ou /dev/cu.usbmodem1101) : simulation hybride")
    p.add_argument("--frames", type=int, default=0, help="nombre d'images puis arrêt (tests)")
    p.add_argument("--screenshot", default=None, help="enregistre la dernière image dans ce fichier PNG")
    return p.parse_args()


KEYS = {
    pygame.K_v: lambda s: s.cmd_car(),
    pygame.K_m: lambda s: s.cmd_car(misparked=True),
    pygame.K_q: lambda s: s.cmd_leave(),
    pygame.K_p: lambda s: s.cmd_pedestrian(),
    pygame.K_o: lambda s: s.cmd_object(),
    pygame.K_f: lambda s: s.cmd_smoke(),
    pygame.K_n: lambda s: s.cmd_night(),
    pygame.K_g: lambda s: s.cmd_fog(),
    pygame.K_a: lambda s: s.cmd_auto(),
}


def main():
    args = parse_args()
    pygame.init()
    screen = pygame.display.set_mode((C.WORLD_W + C.PANEL_W, C.WORLD_H))
    pygame.display.set_caption("ParkAI — simulateur Pygame (équipe FBAIs)")
    clock = pygame.time.Clock()

    classifier = None
    if args.cls_model:
        from sim.models import TFLitePlacesClassifier
        classifier = TFLitePlacesClassifier(args.cls_model)
        print(classifier.check)
    sim = Simulation(seed=args.seed, log_folder=args.logs or None, classifier=classifier)
    if classifier is not None:
        sim.log.add(0.0, sim.world.clock_str(), "ESP32", classifier.check)
    if args.fog_model:
        sim.fog.predictor.load_model(args.fog_model)
        print(sim.fog.predictor.check)
        sim.log.add(0.0, sim.world.clock_str(), "Fog", sim.fog.predictor.check)
    if args.profile:
        sim.world.load_profile_csv(args.profile)
        sim.log.add(0.0, sim.world.clock_str(), "Monde", f"Profil horaire chargé : {args.profile}")
    if args.uno:
        from sim.uno_bridge import UnoBridge
        sim.bridge = UnoBridge(args.uno)
        print("Uno réel :", "prêt" if sim.bridge.ready else "pas de message READY (vérifier le port et le programme)")
    if args.auto:
        sim.cmd_auto()
    renderer = Renderer(screen)
    demo = DemoRunner()
    if args.demo:
        demo.start(sim)

    paused = False
    running = True
    frame = 0
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    paused = not paused
                elif event.key == pygame.K_d:
                    demo.start(sim)
                elif event.key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
                    sim.cmd_clock_speed(2.0)
                elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                    sim.cmd_clock_speed(0.5)
                elif event.key == pygame.K_r and args.logs:
                    path = write_latency_report(sim.latency, args.logs)
                    sim.log.add(sim.now, sim.world.clock_str(), "Simulateur", f"Rapport des délais : {path}")
                elif event.key in KEYS:
                    KEYS[event.key](sim)

        if not paused:
            sim.step(C.DT)
            demo.update(sim)

        blink = int(sim.now * 3) % 2 == 0
        renderer.draw_world(sim, blink)
        renderer.draw_panel(sim)
        renderer.draw_overlay(sim, demo, paused)
        pygame.display.flip()
        clock.tick(C.FPS)

        frame += 1
        if args.frames and frame >= args.frames:
            running = False

    if args.screenshot:
        pygame.image.save(screen, args.screenshot)
    if args.logs:
        path = write_latency_report(sim.latency, args.logs)
        print(f"Rapport des délais enregistré : {os.path.abspath(path)}")
    if sim.bridge is not None:
        sim.bridge.close()
    sim.log.close()
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
