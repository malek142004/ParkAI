"""Tests du pont série simulateur <-> vrai Uno, avec un faux Uno (aucun matériel nécessaire)."""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from fake_uno import FakeUnoPort            # noqa: E402
from sim import config as C                 # noqa: E402
from sim.simulation import Simulation       # noqa: E402
from sim.uno_bridge import PATH_GATE, PATH_SMOKE, UnoBridge  # noqa: E402


def run(sim, seconds):
    for _ in range(int(seconds / C.DT)):
        sim.step(C.DT)
        time.sleep(0.0005)   # laisse le fil de lecture recevoir les réponses


class TestUnoBridge(unittest.TestCase):
    def setUp(self):
        self.port = FakeUnoPort()
        self.sim = Simulation(seed=3)
        self.sim.bridge = UnoBridge(self.port)

    def tearDown(self):
        self.sim.bridge.close()

    def test_ready_and_places_sent(self):
        self.assertTrue(self.sim.bridge.ready)
        run(self.sim, 2)
        self.assertTrue(any(w.startswith("P ") for w in self.port.writes))
        self.assertTrue(any(w.startswith("F ") for w in self.port.writes), "battement de cœur du Fog")

    def test_virtual_car_opens_real_gate_and_latency_measured(self):
        self.sim.cmd_car()
        run(self.sim, 12)
        self.assertGreater(self.sim.latency.stats(PATH_GATE)["n"], 0)
        self.assertEqual(self.sim.bridge.uno_us.get("ouverture"), 64)

    def test_smoke_triggers_real_alarm(self):
        self.sim.cmd_smoke(True)
        run(self.sim, 10)
        st = self.sim.latency.stats(PATH_SMOKE)
        self.assertIsNotNone(st)
        self.assertEqual(self.sim.bridge.status.get("al"), 1)

    def test_real_sensor_adds_car(self):
        n = len(self.sim.world.cars)
        self.port.inject("EV ARRIVEE R 7.8")
        run(self.sim, 0.5)
        self.assertEqual(len(self.sim.world.cars), n + 1)

    def test_fog_down_stops_heartbeat(self):
        run(self.sim, 1.5)
        self.sim.cmd_fog(False)
        before = sum(w.startswith("F ") for w in self.port.writes)
        run(self.sim, 3)
        self.assertEqual(sum(w.startswith("F ") for w in self.port.writes), before)

    def test_ping_rtt(self):
        run(self.sim, 2.5)
        self.assertIsNotNone(self.sim.bridge.rtt_ms)


class FlakyPort(FakeUnoPort):
    """Comme sous Windows : une écriture échoue (WriteFile failed), puis le port se rouvre."""

    def __init__(self):
        super().__init__()
        self.fail_next = 3
        self.reopened = 0

    def write_line(self, text):
        self.fail_next -= 1
        if self.fail_next == 0:
            raise OSError("WriteFile failed (PermissionError(13))")
        super().write_line(text)

    def open(self):
        self.reopened += 1
        self.out.put("READY ParkAI-Uno v1.0 (faux)")


class TestUnoBridgeRobuste(unittest.TestCase):
    def test_write_error_does_not_crash_and_reconnects(self):
        port = FlakyPort()
        sim = Simulation(seed=5)
        sim.bridge = UnoBridge(port)
        run(sim, 6)                      # ne doit pas lever d'exception
        self.assertEqual(sim.bridge.disconnects, 1)
        self.assertGreaterEqual(port.reopened, 1)
        self.assertTrue(sim.bridge.connected and sim.bridge.ready)
        sim.bridge.close()


if __name__ == "__main__":
    unittest.main()
