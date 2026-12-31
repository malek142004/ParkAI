"""Faux Arduino Uno qui parle le même protocole que parkai_uno.ino (tests sans matériel)."""
import queue
import threading


class FakeUnoPort:
    def __init__(self, delay_s=0.0):
        self.out = queue.Queue()
        self.lock = threading.Lock()
        self.places = "LLLL"
        self.gate_open = False
        self.alarm = False
        self.writes = []
        self.out.put("READY ParkAI-Uno v1.0 (faux)")

    def write_line(self, text):
        with self.lock:
            self.writes.append(text)
            cmd, _, arg = text.partition(" ")
            if cmd == "P":
                self.places = arg[:4]
            elif cmd == "G" and not self.alarm and int(arg) >= 400:
                self.alarm = True
                self.gate_open = True
                self.out.put("EV ALARME 40")
            elif cmd == "G" and self.alarm and int(arg) < 300:
                self.alarm = False
                self.out.put("EV FIN_ALARME")
            elif cmd == "C":
                present = float(arg) < 34
                if present and not self.gate_open and not self.alarm:
                    if self.places.count("L") > 0:
                        self.gate_open = True
                        self.out.put("EV OUVERT S 64")
                    else:
                        self.out.put("EV REFUS")
                elif not present and self.gate_open and not self.alarm:
                    self.gate_open = False
                    self.out.put("EV FERME")
            elif cmd == "T":
                self.out.put(f"R {arg}")
            feu = "A" if self.alarm else ("R" if self.places.count("L") == 0 else "V")
            self.out.put(f"ST b={int(self.gate_open)} feu={feu} al={int(self.alarm)} libres={self.places.count('L')} fog=1 hc=-1.0")

    def read_line(self):
        try:
            return self.out.get(timeout=0.05)
        except queue.Empty:
            return None

    def inject(self, line):
        self.out.put(line)

    def close(self):
        pass
