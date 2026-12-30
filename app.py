import difflib
import os
import re
import xml.etree.ElementTree as ET
import zipfile
import streamlit as st

st.set_page_config(page_title="Mein Rezeptfinder", page_icon="🍽️")

# Zentrale Liste: Neue Kategorien künftig einfach hier eintragen!
BASIS_KATEGORIEN = [
    "Delikatessen",
    "Kleine Gerichte",
    "Party Gerichte",
    "Hauptspeisen",
    "Dips",
    "Dessert",
]

MAX_AUSWAHL = 6

# --- HILFSTABELLEN FÜR MENGEN & EINHEITEN ---
ZAHL_MUSTER = r"(?:\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|\d+(?:[.,]\d+)?)"

# Einheiten, die direkt ohne Leerzeichen hinter der Zahl stehen dürfen (z. B. "200g", "1l")
ANGEHAENGTE_EINHEITEN = {
    "g": "g",
    "gr": "g",
    "gramm": "g",
    "mg": "mg",
    "kg": "kg",
    "kilogramm": "kg",
    "ml": "ml",
    "milliliter": "ml",
    "cl": "cl",
    "dl": "dl",
    "l": "l",
    "ltr": "l",
    "liter": "l",
    "el": "el",
    "tl": "tl",
}

# Einheiten, die nur mit Leerzeichen nach der Zahl erkannt werden (z. B. "1 Dose")
GETRENNTE_EINHEITEN = {
    "esslöffel": "el",
    "teelöffel": "tl",
    "dose": "dose",
    "dosen": "dose",
    "pck": "pck",
    "pkg": "pck",
    "packung": "pck",
    "packungen": "pck",
    "päckchen": "pck",
    "becher": "becher",
    "glas": "glas",
    "gläser": "glas",
    "scheibe": "scheibe",
    "scheiben": "scheibe",
    "stange": "stange",
    "stangen": "stange",
    "zweig": "zweig",
    "zweige": "zweig",
    "bund": "bund",
    "bunde": "bund",
    "tasse": "tasse",
    "tassen": "tasse",
    "handvoll": "handvoll",
    "stück": "stk",
    "stk": "stk",
    "st": "stk",
    "spritzer": "spritzer",
    "tropfen": "tropfen",
    "flasche": "flasche",
    "flaschen": "flasche",
    "kugel": "kugel",
    "kugeln": "kugel",
    "blatt": "blatt",
    "blätter": "blatt",
    "würfel": "wuerfel",
    "tube": "tube",
    "tuben": "tube",
    "schuss": "schuss",
    "prise": "prise",
    "prisen": "prise",
    "msp": "msp",
    "messerspitze": "msp",
    "messerspitzen": "msp",
    "zehe": "zehe",
    "zehen": "zehe",
    "knolle": "knolle",
    "knollen": "knolle",
    "kopf": "kopf",
    "köpfe": "kopf",
    "netz": "netz",
    "netze": "netz",
    "schale": "schale",
    "schalen": "schale",
    "tafel": "tafel",
    "tafeln": "tafel",
    "rolle": "rolle",
    "rollen": "rolle",
    "beutel": "beutel",
    "tüte": "tuete",
    "tüten": "tuete",
}

ALLE_EINHEITEN = {**ANGEHAENGTE_EINHEITEN, **GETRENNTE_EINHEITEN}

# Anzeigeform: (Singular, Plural)
EINHEIT_ANZEIGE = {
    "g": ("g", "g"),
    "mg": ("mg", "mg"),
    "kg": ("kg", "kg"),
    "ml": ("ml", "ml"),
    "l": ("l", "l"),
    "el": ("EL", "EL"),
    "tl": ("TL", "TL"),
    "dose": ("Dose", "Dosen"),
    "pck": ("Pck.", "Pck."),
    "becher": ("Becher", "Becher"),
    "glas": ("Glas", "Gläser"),
    "scheibe": ("Scheibe", "Scheiben"),
    "stange": ("Stange", "Stangen"),
    "zweig": ("Zweig", "Zweige"),
    "bund": ("Bund", "Bund"),
    "tasse": ("Tasse", "Tassen"),
    "handvoll": ("Handvoll", "Handvoll"),
    "stk": ("Stk.", "Stk."),
    "spritzer": ("Spritzer", "Spritzer"),
    "tropfen": ("Tropfen", "Tropfen"),
    "flasche": ("Flasche", "Flaschen"),
    "kugel": ("Kugel", "Kugeln"),
    "blatt": ("Blatt", "Blätter"),
    "wuerfel": ("Würfel", "Würfel"),
    "tube": ("Tube", "Tuben"),
    "schuss": ("Schuss", "Schuss"),
    "prise": ("Prise", "Prisen"),
    "msp": ("Msp.", "Msp."),
    "zehe": ("Zehe", "Zehen"),
    "knolle": ("Knolle", "Knollen"),
    "kopf": ("Kopf", "Köpfe"),
    "netz": ("Netz", "Netze"),
    "schale": ("Schale", "Schalen"),
    "tafel": ("Tafel", "Tafeln"),
    "rolle": ("Rolle", "Rollen"),
    "beutel": ("Beutel", "Beutel"),
    "tuete": ("Tüte", "Tüten"),
}

# Gängige Pluralformen zum sauberen Zusammenführen (z. B. "Zwiebeln" -> "Zwiebel")
PLURAL_ZU_SINGULAR = {
    "eier": "ei",
    "äpfel": "apfel",
    "tomaten": "tomate",
    "zwiebeln": "zwiebel",
    "frühlingszwiebeln": "frühlingszwiebel",
    "lauchzwiebeln": "lauchzwiebel",
    "knoblauchzehen": "knoblauchzehe",
    "zehen": "zehe",
    "kartoffeln": "kartoffel",
    "süßkartoffeln": "süßkartoffel",
    "karotten": "karotte",
    "möhren": "möhre",
    "gurken": "gurke",
    "zitronen": "zitrone",
    "limetten": "limette",
    "orangen": "orange",
    "bananen": "banane",
    "birnen": "birne",
    "avocados": "avocado",
    "paprikas": "paprika",
    "schalotten": "schalotte",
    "champignons": "champignon",
    "pilze": "pilz",
    "auberginen": "aubergine",
    "zucchinis": "zucchini",
    "chilischoten": "chilischote",
    "chilis": "chili",
    "oliven": "olive",
    "erbsen": "erbse",
    "bohnen": "bohne",
    "linsen": "linse",
    "kichererbsen": "kichererbse",
    "nudeln": "nudel",
    "tortillas": "tortilla",
    "wraps": "wrap",
    "bagels": "bagel",
    "brötchen": "brötchen",
    "erdbeeren": "erdbeere",
    "himbeeren": "himbeere",
    "blaubeeren": "blaubeere",
    "heidelbeeren": "heidelbeere",
    "nüsse": "nuss",
    "walnüsse": "walnuss",
    "haselnüsse": "haselnuss",
    "mandeln": "mandel",
}

SINGULAR_ZU_PLURAL = {
    "ei": "eier",
    "apfel": "äpfel",
    "tomate": "tomaten",
    "zwiebel": "zwiebeln",
    "frühlingszwiebel": "frühlingszwiebeln",
    "lauchzwiebel": "lauchzwiebeln",
    "knoblauchzehe": "knoblauchzehen",
    "zehe": "zehen",
    "kartoffel": "kartoffeln",
    "süßkartoffel": "süßkartoffeln",
    "karotte": "karotten",
    "möhre": "möhren",
    "gurke": "gurken",
    "zitrone": "zitronen",
    "limette": "limetten",
    "orange": "orangen",
    "banane": "bananen",
    "birne": "birnen",
    "avocado": "avocados",
    "schalotte": "schalotten",
    "champignon": "champignons",
    "pilz": "pilze",
    "aubergine": "auberginen",
    "chilischote": "chilischoten",
    "olive": "oliven",
    "tortilla": "tortillas",
    "wrap": "wraps",
    "bagel": "bagels",
}

_REGEX_ANGEHAENGT = "|".join(
    sorted(ANGEHAENGTE_EINHEITEN.keys(), key=len, reverse=True)
)
_REGEX_ALLE = "|".join(sorted(ALLE_EINHEITEN.keys(), key=len, reverse=True))


# --- DATEI & PARSER ---
def odt_text_auslesen(datei_quelle):
    """Liest Text aus einer .odt-Datei und erkennt, ob eine Zeile ein Listenpunkt ist."""
    with zipfile.ZipFile(datei_quelle, "r") as odt:
        xml_content = odt.read("content.xml")

    tree = ET.fromstring(xml_content)
    eltern_map = {c: p for p in tree.iter() for c in p}

    zeilen = []
    for elem in tree.iter():
        if elem.tag.endswith("}p") or elem.tag.endswith("}h"):
            text = "".join(elem.itertext()).strip()
            if not text:
                continue

            ist_listenpunkt = False
            aktuell = elem
            while aktuell in eltern_map:
                aktuell = eltern_map[aktuell]
                if aktuell.tag.endswith("}list-item"):
                    ist_listenpunkt = True
                    break

            zeilen.append({"text": text, "ist_liste": ist_listenpunkt})
    return zeilen


def finde_passende_kategorie(rezept_name, kategorie_zuordnung):
    """Findet die Kategorie auch bei kleinen Schreibunterschieden."""
    name_clean = rezept_name.strip().lower()
    if name_clean in kategorie_zuordnung:
        return kategorie_zuordnung[name_clean]

    if "avocado" in name_clean and "bagel" in name_clean:
        return ("Kleine Gerichte", None)

    beste_uebereinstimmung = difflib.get_close_matches(
        name_clean, kategorie_zuordnung.keys(), n=1, cutoff=0.75
    )
    if beste_uebereinstimmung:
        return kategorie_zuordnung[beste_uebereinstimmung[0]]

    return ("Allgemein", None)


def rezepte_parsen(zeilen):
    """Sortiert den Text in Kategorien, Unterkategorien, Rezepte, Zutaten und Zubereitung."""
    unterkategorien = ["standard", "exotisch"]

    rezepte = []
    aktuelles_rezept = None
    modus = None

    kategorie_zuordnung = {}
    aktuelle_kat = "Allgemein"
    aktuelle_unterkat = None

    # 1. Inhaltsverzeichnis am Anfang der Datei auslesen
    for i, eintrag in enumerate(zeilen):
        z = eintrag["text"]

        if i + 1 < len(zeilen) and zeilen[i + 1]["text"].lower().startswith(
            "zutaten:"
        ):
            break

        matched_kat = next(
            (k for k in BASIS_KATEGORIEN if k.lower() == z.lower()), None
        )
        if matched_kat:
            aktuelle_kat = matched_kat
            aktuelle_unterkat = None
        elif z.lower() in unterkategorien:
            aktuelle_unterkat = z.capitalize()
        elif z.lower() != "rezepte":
            kategorie_zuordnung[z.lower()] = (aktuelle_kat, aktuelle_unterkat)

    # 2. Eigentliche Rezepte auslesen
    for i, eintrag in enumerate(zeilen):
        zeile = eintrag["text"]
        ist_liste = eintrag["ist_liste"]

        if zeile.lower().startswith("zutaten:"):
            rezept_name = zeilen[i - 1]["text"]
            kat, unterkat = finde_passende_kategorie(
                rezept_name, kategorie_zuordnung
            )
            aktuelles_rezept = {
                "name": rezept_name,
                "kategorie": kat,
                "unterkategorie": unterkat,
                "zutaten": [],
                "zubereitung": [],
            }
            rezepte.append(aktuelles_rezept)
            modus = "zutaten"
        elif zeile.lower().startswith("zubereitung:"):
            modus = "zubereitung"
        elif aktuelles_rezept is not None:
            if i + 1 < len(zeilen) and zeilen[i + 1][
                "text"
            ].lower().startswith("zutaten:"):
                modus = None
                continue

            if modus == "zutaten":
                ist_zwischenueberschrift = not ist_liste
                aktuelles_rezept["zutaten"].append(
                    {"text": zeile, "ist_ueberschrift": ist_zwischenueberschrift}
                )
            elif modus == "zubereitung":
                aktuelles_rezept["zubereitung"].append(zeile)

    return [r for r in rezepte if len(r["zutaten"]) > 0]


# --- ZAHLEN, SKALIERUNG & EINKAUFSLISTE ---
def formatiere_faktor(faktor):
    """Formatiert den Faktor schön mit Komma (z. B. 0,5x, 1x, 1,5x)."""
    if float(faktor).is_integer():
        return f"{int(faktor)}x"
    return f"{faktor:.1f}x".replace(".", ",")


def _normalisiere_brueche(text):
    bruch_map = {
        "½": "1/2",
        "¼": "1/4",
        "¾": "3/4",
        "⅓": "1/3",
        "⅔": "2/3",
        "⅛": "1/8",
    }
    t = text.strip()
    for symbol, ersatz in bruch_map.items():
        t = re.sub(rf"(\d){symbol}", rf"\1 {ersatz}", t)
        t = t.replace(symbol, ersatz)
    return t


def _parse_zahl(roh_zahl):
    roh_zahl = roh_zahl.strip()
    if "/" in roh_zahl:
        roh_norm = re.sub(r"\s*/\s*", "/", roh_zahl)
        teile = roh_norm.split()
        if len(teile) == 2 and "/" in teile[1]:
            ganz = float(teile[0])
            zaehler, nenner = teile[1].split("/")
            return ganz + (float(zaehler) / float(nenner))
        zaehler, nenner = roh_norm.split("/")
        return float(zaehler) / float(nenner)
    return float(roh_zahl.replace(",", "."))


def _formatiere_zahl(wert):
    gerundet = round(wert, 2)
    if gerundet.is_integer():
        return str(int(gerundet))
    return f"{gerundet:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def skaliere_zutat(zeile, faktor):
    """Multipliziert Zahlen/Brüche (auch 'ca.' und Bereiche wie '1-2') am Zeilenanfang."""
    if faktor == 1:
        return zeile

    text = _normalisiere_brueche(zeile)

    # Bereichsangaben wie "1-2 EL Öl" oder "ca. 2–3 Tomaten"
    match_bereich = re.match(
        rf"^((?:ca\.\s*|etwa\s+)?)({ZAHL_MUSTER})(\s*[-–]\s*)({ZAHL_MUSTER})(.*)$",
        text,
        flags=re.IGNORECASE,
    )
    if match_bereich:
        try:
            prefix, z1_roh, trenner, z2_roh, rest = match_bereich.groups()
            z1 = _formatiere_zahl(_parse_zahl(z1_roh) * faktor)
            z2 = _formatiere_zahl(_parse_zahl(z2_roh) * faktor)
            return f"{prefix}{z1}{trenner}{z2}{rest}"
        except (ValueError, ZeroDivisionError):
            return zeile

    # Einzelzahl wie "200g Mehl", "1,5 EL Öl" oder "1/2 TL Salz"
    match_einzel = re.match(
        rf"^((?:ca\.\s*|etwa\s+)?)({ZAHL_MUSTER})(.*)$",
        text,
        flags=re.IGNORECASE,
    )
    if not match_einzel:
        return zeile

    try:
        prefix, z_roh, rest = match_einzel.groups()
        z_neu = _formatiere_zahl(_parse_zahl(z_roh) * faktor)
        return f"{prefix}{z_neu}{rest}"
    except (ValueError, ZeroDivisionError):
        return zeile


def _normalisiere_zutat_name(name):
    """Erstellt einen Vergleichsschlüssel für den Zutatennamen (inkl. Singular/Plural)."""
    sauber = re.sub(r"\s+", " ", name.strip(" ,;:.")).lower()
    woerter = sauber.split(" ")
    if woerter:
        letztes = woerter[-1]
        if letztes in PLURAL_ZU_SINGULAR:
            woerter[-1] = PLURAL_ZU_SINGULAR[letztes]
    return " ".join(woerter)


def _auto_plural(name):
    """Setzt das letzte Wort in den Plural, falls eindeutig bekannt (z. B. Zwiebel -> Zwiebeln)."""
    woerter = name.split(" ")
    if not woerter:
        return name
    letztes = woerter[-1]
    lower = letztes.lower()
    if lower in SINGULAR_ZU_PLURAL:
        plural = SINGULAR_ZU_PLURAL[lower]
        if letztes[0].isupper():
            plural = plural[0].upper() + plural[1:]
        woerter[-1] = plural
    return " ".join(woerter)


def zerlege_zutat(zeile):
    """Zerlegt eine Zutatenzeile in (menge, einheit, name, hat_ca)."""
    text = _normalisiere_brueche(zeile)
    original_sauber = re.sub(r"\s+", " ", zeile.strip())

    # Bereichsangaben wie "1-2 EL Öl" unverändert lassen, um keine falsche Summe zu erzeugen
    if re.match(
        rf"^(?:ca\.\s*|etwa\s+)?{ZAHL_MUSTER}\s*[-–]\s*{ZAHL_MUSTER}",
        text,
        flags=re.IGNORECASE,
    ):
        return None, "", original_sauber, False

    match = re.match(
        rf"^((?:ca\.\s*|etwa\s+)
