"""Paramètres de la simulation ParkAI.

Toutes les valeurs « métier » (seuils, délais, vitesses) sont regroupées ici pour
pouvoir les ajuster sans toucher au reste du code. 1 pixel = 1 cm sur la maquette.
"""

# ---------------------------------------------------------------- fenêtre
WORLD_W, WORLD_H = 840, 720          # zone du parking (à gauche)
PANEL_W = 440                        # tableau de bord (à droite)
FPS = 50                             # 50 images/s -> pas de temps de 20 ms
DT = 1.0 / FPS                       # boucle de l'Uno simulée à la même cadence

# ---------------------------------------------------------------- géométrie (cm)
LANE_Y = 430                         # axe de la voie d'entrée / allée / sortie
LANE_HALF = 30                       # demi-largeur de voie
PLACES_X = [220, 330, 440, 550]      # bord gauche de chaque place
PLACE_W, PLACE_TOP, PLACE_BOTTOM = 110, 200, 345
ENTRY_GATE_X = 130                   # barrière d'entrée (servo MG90S)
EXIT_GATE_X = 740                    # barrière de sortie (servo SG90)
WALKWAY_Y = 510                      # trottoir piéton sous l'allée
CAR_LEN, CAR_WID = 62, 32

# position des composants (pour l'affichage et les distances)
# HC-SR04 fixé au-dessus de la zone d'arrêt devant la barrière, il regarde vers le sol
HCSR04_ZONE = (ENTRY_GATE_X - 80, ENTRY_GATE_X - 6)  # zone couverte (x min, x max)
HCSR04_POS = ((HCSR04_ZONE[0] + HCSR04_ZONE[1]) / 2, LANE_Y - 52)
IR_X = 705                                      # faisceau IR en travers de la voie, avant la barrière de sortie
PIR_ZONE = (20, 360, 360, 190)                  # x, y, w, h couverts par le PIR
CAMERA_POS = (440, 110)
MQ2_POS = (790, 150)
LDR_POS = (700, 110)
FAN_POS = (790, 240)
LAMPS = [(250, 485), (450, 485), (650, 485)]
TRAFFIC_LIGHT_POS = (92, 300)
TM1637_POS = (20, 250)

# ---------------------------------------------------------------- mouvements
CAR_SPEED = 110.0                    # cm/s sur la maquette
PED_SPEED = 45.0
SERVO_SPEED_DEG_S = 180.0            # 90° en 0,5 s (barrière de démonstration)
GATE_OPEN_DEG = 90.0
GATE_PASSABLE_DEG = 80.0             # une voiture passe au-delà de cet angle
CAR_WAIT_FULL_S = 6.0                # une voiture refusée repart après ce délai
PARK_TIME_S = (25.0, 60.0)           # durée de stationnement aléatoire (mode auto)

# ---------------------------------------------------------------- capteurs
HCSR04_HEIGHT_CM = 40.0             # hauteur du capteur au-dessus du sol (maquette)
CAR_HEIGHT_CM = 12.0                 # hauteur d'une voiture jouet
PED_HEIGHT_CM = 9.0                  # hauteur d'une figurine
HCSR04_NOISE_CM = 0.6
HCSR04_DETECT_CM = 34.0              # présence si la distance mesurée < 34 cm
VEHICLE_CONFIRM_S = 0.25             # présence stable avant de décider (anti-rebond)
GATE_CLOSE_AFTER_S = 0.8             # fermeture 0,8 s après le passage complet
MQ2_BASE_ADC = 120
MQ2_GAIN_ADC = 820
MQ2_TAU_S = 2.0                      # temps de réponse du capteur (physique)
MQ2_ALARM_ON = 400                   # seuil d'alarme (ADC 0-1023)
MQ2_ALARM_OFF = 300                  # hystérésis
ALARM_HOLD_S = 5.0                   # l'alarme reste active au moins 5 s
LDR_DARK_ADC = 350                   # en dessous : il fait sombre
LIGHT_HOLD_S = 30.0                  # éclairage maintenu 30 s après le dernier mouvement

# ---------------------------------------------------------------- ESP32-CAM (IA)
CAMERA_PERIOD_S = 1.0                # 1 image par seconde (cahier des charges)
INFERENCE_MS_PER_PLACE = (18, 35)    # temps d'inférence simulé par place
UART_MS = 5                          # liaison série ESP32 -> Uno
# classifieur simulé : probabilité de bonne réponse selon l'éclairage
ACC_DAY = 0.96
ACC_NIGHT_LIT = 0.93
ACC_NIGHT_DARK = 0.80
CLASSES = ["L", "V", "M", "A"]       # Libre, Voiture, Mal garée, Autre
CONF_MIN = 0.60                      # seuil de rejet : en dessous, la place garde son état précédent
CLASS_NAMES = {"L": "LIBRE", "V": "VOITURE", "M": "MAL GARÉE", "A": "AUTRE"}

# ---------------------------------------------------------------- Fog
MQTT_MS = (20, 80)                   # latence Wi-Fi local + MQTT
SIM_MIN_PER_REAL_S = 1.0             # horloge : 1 s réelle = 1 min simulée
START_CLOCK_MIN = 7 * 60 + 30        # 07:30
PREDICT_EVERY_SIM_MIN = 5            # prédiction recalculée toutes les 5 min
PREDICT_HORIZON_MIN = 30
ORANGE_THRESHOLD = 0.85              # feu orange si occupation prévue >= 85 %

# ---------------------------------------------------------------- délais visés (cahier, section C3)
TARGETS_S = {
    "Véhicule → barrière": 1.0,
    "Image → LED place": 1.0,
    "Fumée → alarme": 0.2,
    "Piéton → éclairage": 0.2,
    "Edge → Fog": 0.1,
    "Prédiction → feu": 1.0,
}
