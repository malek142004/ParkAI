"""Mesure des délais (comparés aux cibles du cahier des charges) et journal d'événements."""
import csv
import os
import statistics
import time

from . import config as C


class LatencyTracker:
    def __init__(self):
        self.samples = {k: [] for k in C.TARGETS_S}

    def record(self, path, seconds):
        self.samples.setdefault(path, []).append(max(0.0, seconds))

    def stats(self, path):
        s = self.samples.get(path, [])
        if not s:
            return None
        ordered = sorted(s)
        p95 = ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]
        target = C.TARGETS_S.get(path)
        return {
            "n": len(s),
            "mean": statistics.fmean(s),
            "p95": p95,
            "max": ordered[-1],
            "target": target,
            "ok": target is None or ordered[-1] <= target,
        }


class EventLog:
    """Journal des événements ; écrit aussi un fichier CSV si un dossier est donné."""

    def __init__(self, folder=None, keep=8):
        self.lines = []
        self.keep = keep
        self._writer = None
        self._file = None
        if folder:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, time.strftime("evenements_%Y%m%d_%H%M%S.csv"))
            self._file = open(path, "w", newline="", encoding="utf-8")
            self._writer = csv.writer(self._file, delimiter=";")
            self._writer.writerow(["t_s", "horloge", "source", "evenement"])
            self.path = path
        else:
            self.path = None

    def add(self, t, clock, source, text):
        self.lines.append((t, clock, source, text))
        self.lines = self.lines[-self.keep:]
        if self._writer:
            self._writer.writerow([f"{t:.3f}", clock, source, text])
            self._file.flush()

    def close(self):
        if self._file:
            self._file.close()


def write_latency_report(tracker, folder):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime("delais_%Y%m%d_%H%M%S.csv"))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["chemin", "n", "moyenne_s", "p95_s", "max_s", "cible_s", "respecte"])
        for k in tracker.samples:
            s = tracker.stats(k)
            if s:
                w.writerow([k, s["n"], f"{s['mean']:.3f}", f"{s['p95']:.3f}", f"{s['max']:.3f}",
                            s["target"], "oui" if s["ok"] else "non"])
    return path
