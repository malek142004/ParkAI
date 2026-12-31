"""Démonstration automatique (touche D) : les scénarios du cahier des charges, avec légende."""

DEMO = [
    # (instant en s depuis le début de la démo, légende, action)
    (0.0, "1/7  Une voiture arrive : places libres → la barrière s'ouvre", lambda s: s.cmd_car()),
    (10.0, "2/7  Deuxième voiture : une ouverture de barrière par voiture", lambda s: s.cmd_car()),
    (19.0, "3/7  Un piéton traverse l'entrée : la barrière reste fermée", lambda s: s.cmd_pedestrian()),
    (29.0, "4/7  Voiture mal garée : LED qui clignotent + bip", lambda s: s.cmd_car(misparked=True)),
    (42.0, "5/7  La nuit : le piéton allume l'éclairage (PIR + LDR)", lambda s: (s.cmd_night(), s.cmd_pedestrian())),
    (56.0, "6/7  Le nœud Fog tombe en panne : l'Edge continue seul", lambda s: (s.cmd_night(), s.cmd_fog(False), s.cmd_leave())),
    (68.0, "7/7  Fumée ! Alarme, ventilateur, barrières ouvertes", lambda s: s.cmd_smoke(True)),
    (80.0, "Fumée évacuée, retour au fonctionnement normal", lambda s: (s.cmd_smoke(False), s.cmd_fog(True))),
    (105.0, "Fin de la démo", lambda s: None),
]


class DemoRunner:
    def __init__(self):
        self.active = False
        self.t0 = 0.0
        self.index = 0
        self.caption = ""

    def start(self, sim):
        self.active = True
        self.t0 = sim.now
        self.index = 0
        self.caption = ""

    def update(self, sim):
        if not self.active:
            return
        while self.index < len(DEMO) and sim.now - self.t0 >= DEMO[self.index][0]:
            _, caption, action = DEMO[self.index]
            self.caption = caption
            action(sim)
            self.index += 1
        if self.index >= len(DEMO) and sim.now - self.t0 > DEMO[-1][0] + 4:
            self.active = False
            self.caption = ""
