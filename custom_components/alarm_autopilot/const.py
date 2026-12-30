"""Vaste namen en standaardwaarden."""

DOMAIN = "alarm_autopilot"
PLATFORMS = ["binary_sensor", "sensor", "switch"]

# Basis (staat in entry.data)
PANEEL = "paneel"
CODE = "code"
NACHT = "nacht"
NACHTSTANDEN = {"armed_home": "alarm_arm_home", "armed_night": "alarm_arm_night"}

# Aanwezigheid
PERSONEN = "personen"
WEG_NA = "weg_na"
NIEMAND_THUIS = "niemand_thuis"

# Opstaan
OP_SENSOR = "op_sensor"
OP_BEVESTIGING = "op_bevestiging"
OP_WAARDE_1 = "op_waarde_1"
OP_GRENS_1 = "op_grens_1"
OP_WAARDE_2 = "op_waarde_2"
OP_GRENS_2 = "op_grens_2"
OP_VANAF = "op_vanaf"
OP_TOT = "op_tot"
OP_WACHTTIJD = "op_wachttijd"
OP_TOILET = "op_toilet"
OP_SLIM_VANAF = "op_slim_vanaf"
OP_TOILET_WACHT = "op_toilet_wacht"

# Alarm gaat af
SIRENES = "sirenes"
VOLUMES = "volumes"
VOLUME_HARD = "volume_hard"
VOLUME_ZACHT = "volume_zacht"
KEER_HARD = "keer_hard"
KEER_ZACHT = "keer_zacht"
SIRENE_AAN = "sirene_aan"
SIRENE_UIT = "sirene_uit"
HERHAAL_NA = "herhaal_na"
LAMPEN = "lampen"
LAMPLABELS = "lamplabels"
KNIPPER = "knipper"
AAN_LAMPEN = "aan_lampen"
AAN_LABELS = "aan_labels"
AAN_GEDRAG = "aan_gedrag"
AAN_KLEUR = "aan_kleur"
AAN_HELDER = "aan_helder"
LAMP_GEDRAG = "lamp_gedrag"  # alleen nog in 0.3.0, zie de migratie
LAMP_KLEUR = "lamp_kleur"
LAMP_HELDER = "lamp_helder"
LAMP_KNIPPER = "knipperen"
LAMP_VAST = "vast"
LAMP_WIT = "alleen_aan"

# Telegram
ONTVANGERS = "ontvangers"
TITEL = "titel"
TEKST_AF = "tekst_af"
TEKST_VRAAG = "tekst_vraag"
TEKST_JA = "tekst_ja"
TEKST_NEE = "tekst_nee"
TEKST_UITGEZET = "tekst_uitgezet"
TEKST_BLIJFT = "tekst_blijft"
TEKST_AAN = "tekst_aan"
TEKST_UIT = "tekst_uit"
TEKST_OPSTAAN = "tekst_opstaan"
MELD_STATUS = "meld_status"
MELD_OPSTAAN = "meld_opstaan"
VRAAG_UITZETTEN = "vraag_uitzetten"

# Schakelaar
KNOPPEN = "knoppen"
KNOP_EVENTS = "knop_events"
KNOP_LAMP = "knop_lamp"
KNOP_KELVIN = "knop_kelvin"
KNOP_HELDER = "knop_helder"
KNOP_DIM = "knop_dim"
KNOP_LAMPEN_UIT = "knop_lampen_uit"
KNOP_SLOTEN = "knop_sloten"

STANDAARD = {
    WEG_NA: 5,
    OP_VANAF: "05:00:00",
    OP_TOT: "12:00:00",
    OP_WACHTTIJD: 10,
    OP_SLIM_VANAF: "06:00:00",
    OP_TOILET_WACHT: 12,
    VOLUME_HARD: "max",
    VOLUME_ZACHT: "low",
    KEER_HARD: 3,
    KEER_ZACHT: 3,
    SIRENE_AAN: 10,
    SIRENE_UIT: 8,
    HERHAAL_NA: 20,
    KNIPPER: 0.5,
    LAMP_KLEUR: [255, 0, 0],
    LAMP_HELDER: 100,
    AAN_GEDRAG: LAMP_WIT,
    AAN_KLEUR: [255, 0, 0],
    AAN_HELDER: 100,
    MELD_STATUS: True,
    MELD_OPSTAAN: True,
    VRAAG_UITZETTEN: True,
    KNOP_KELVIN: 4000,
    KNOP_HELDER: 100,
    KNOP_DIM: 10,
}

# Alle opties waarin entiteiten staan, voor de controle op ontbrekende entiteiten.
ENTITEIT_OPTIES = (
    PERSONEN,
    NIEMAND_THUIS,
    OP_SENSOR,
    OP_BEVESTIGING,
    OP_WAARDE_1,
    OP_WAARDE_2,
    OP_TOILET,
    SIRENES,
    VOLUMES,
    LAMPEN,
    AAN_LAMPEN,
    ONTVANGERS,
    KNOP_EVENTS,
    KNOP_LAMP,
    KNOP_LAMPEN_UIT,
    KNOP_SLOTEN,
)

# Eigen knopteksten, zodat een andere automatisering er niet op reageert.
KNOP_JA = "/alarm_autopilot_ja"
KNOP_NEE = "/alarm_autopilot_nee"
