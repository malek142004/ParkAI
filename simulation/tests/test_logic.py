"""Tests des scénarios du cahier des charges, sans écran (pygame non nécessaire).

Lancer depuis le dossier parkai_sim :  python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim import config as C          # noqa: E402
from sim.simulation import Simulation  # noqa: E402


def make(accuracy=1.0):
    return Simulation(seed=1, accuracy=accuracy)


class ScenarioTests(unittest.TestCase):
    def test_voiture_entre_et_se_gare(self):
        s = make()
        s.run(2)
        s.cmd_car(park_time=None)
        s.run(15)
        self.assertEqual(s.world.gt.count("V"), 1)
        self.assertEqual(s.uno.cam_states.count("V"), 1)
        self.assertTrue(s.act.entry_gate.is_closed, "la barrière doit se refermer après le passage")
        self.assertEqual(s.uno.entries, 1)
        st = s.latency.stats("Véhicule → barrière")
        self.assertIsNotNone(st)
        self.assertLessEqual(st["max"], C.TARGETS_S["Véhicule → barrière"])
        self.assertEqual(s.act.place_leds.count("red"), 1)
        self.assertEqual(s.act.display.text, "P  3")

    def test_deux_voitures_une_ouverture_chacune(self):
        s = make()
        s.run(1)
        s.cmd_car()
        s.cmd_car()
        s.run(30)
        self.assertEqual(s.world.gt.count("V"), 2)
        self.assertEqual(s.uno.entries, 2)

    def test_parking_complet_refuse(self):
        s = make()
        for _ in range(4):
            s.cmd_car()
            s.run(9)
        s.run(5)
        self.assertEqual(s.uno.cam_states.count("V"), 4)
        self.assertEqual(s.act.display.text, "FULL")
        self.assertEqual(s.act.traffic_light, "red")
        s.cmd_car()
        s.run(12)
        self.assertEqual(s.uno.entries, 4, "la 5e voiture ne doit pas entrer")
        self.assertGreaterEqual(s.uno.refusals, 1)
        self.assertEqual(s.world.refused, 1)

    def test_pieton_n_ouvre_pas_et_allume_la_nuit(self):
        s = make()
        s.world.forced_night = True
        s.run(2)
        s.cmd_pedestrian()
        opened = False
        lit = False
        for _ in range(int(20 / C.DT)):
            s.step()
            opened |= s.act.entry_gate.angle > 5
            lit |= s.act.lamps_on
        self.assertFalse(opened, "un piéton ne doit pas ouvrir la barrière")
        self.assertTrue(lit, "l'éclairage doit s'allumer la nuit")
        st = s.latency.stats("Piéton → éclairage")
        self.assertLessEqual(st["max"], C.TARGETS_S["Piéton → éclairage"])

    def test_pas_d_eclairage_le_jour(self):
        s = make()
        s.run(1)
        s.cmd_pedestrian()
        lit = False
        for _ in range(int(15 / C.DT)):
            s.step()
            lit |= s.act.lamps_on
        self.assertFalse(lit)

    def test_fumee_alarme(self):
        s = make()
        s.run(2)
        s.cmd_smoke(True)
        s.run(8)
        self.assertTrue(s.uno.alarm)
        self.assertTrue(s.act.fan.on)
        self.assertTrue(s.act.entry_gate.is_open and s.act.exit_gate.is_open)
        self.assertEqual(s.act.traffic_light, "red")
        self.assertEqual(s.act.display.text, " FEU")
        st = s.latency.stats("Fumée → alarme")
        self.assertLessEqual(st["max"], C.TARGETS_S["Fumée → alarme"])
        s.cmd_smoke(False)
        s.run(40)
        self.assertFalse(s.uno.alarm, "l'alarme doit s'arrêter quand la fumée est évacuée")
        self.assertFalse(s.act.fan.on)

    def test_fog_hors_ligne_edge_continue(self):
        s = make()
        s.run(3)
        s.cmd_fog(False)
        s.run(35)
        self.assertFalse(s.uno.fog_ok(s.now))
        s.cmd_car()
        s.run(15)
        self.assertEqual(s.uno.entries, 1, "l'entrée doit marcher sans le Fog")
        s.cmd_smoke(True)
        s.run(8)
        self.assertTrue(s.uno.alarm, "l'alarme doit marcher sans le Fog")

    def test_voiture_mal_garee(self):
        s = make()
        s.run(1)
        s.cmd_car(misparked=True)
        s.run(15)
        self.assertEqual(s.world.gt.count("M"), 2)
        self.assertIn("M", s.uno.cam_states)
        self.assertTrue(any(s.act.place_blink))

    def test_sortie(self):
        s = make()
        s.run(1)
        s.cmd_car()
        s.run(14)
        s.cmd_leave()
        opened = False
        for _ in range(int(20 / C.DT)):
            s.step()
            opened |= s.act.exit_gate.is_open
        self.assertTrue(opened)
        self.assertTrue(s.act.exit_gate.is_closed)
        self.assertEqual(s.uno.exits, 1)
        self.assertEqual(s.world.gt.count("V"), 0)
        self.assertEqual(len(s.world.cars), 0)

    def test_objet_classe_autre(self):
        s = make()
        s.run(1)
        s.cmd_object()
        s.run(3)
        self.assertIn("A", s.uno.cam_states)
        self.assertEqual(s.act.display.text, "P  3")

    def test_fog_predit_et_feu_orange(self):
        s = make()
        s.world.clock_min = 8 * 60 + 30     # 08:30 : le parking se remplit vite
        for _ in range(3):
            s.cmd_car()
            s.run(9)
        s.run(8)
        self.assertIsNotNone(s.fog.prediction)
        self.assertTrue(s.fog.orange, f"prévision {s.fog.prediction}")
        self.assertEqual(s.act.traffic_light, "orange")
        st = s.latency.stats("Prédiction → feu")
        self.assertLessEqual(st["max"], C.TARGETS_S["Prédiction → feu"])
        self.assertLessEqual(s.latency.stats("Edge → Fog")["max"], C.TARGETS_S["Edge → Fog"])

    def test_trafic_auto_longue_duree(self):
        s = Simulation(seed=7)            # classifieur bruité, comme en vrai
        s.cmd_auto()
        s.world.clock_speed = 5
        s.run(600)
        self.assertGreater(s.uno.entries, 5)
        self.assertLessEqual(len(s.world.cars), 9)
        self.assertIsNotNone(s.fog.mae)


if __name__ == "__main__":
    unittest.main(verbosity=2)
