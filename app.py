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
        rf"^((?:ca\.\s*|etwa\s+)?)({ZAHL_MUSTER})(.*)$",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None, "", original_sauber, False

    prefix, z_roh, rest = match.groups()
    hat_ca = bool(prefix.strip())
    try:
        menge = _parse_zahl(z_roh)
    except (ValueError, ZeroDivisionError):
        return None, "", original_sauber, False

    hatte_leerzeichen = rest.startswith((" ", "\t"))
    rest_stripped = rest.lstrip()

    einheit = ""
    name = rest_stripped

    pattern = _REGEX_ALLE if hatte_leerzeichen else _REGEX_ANGEHAENGT
    unit_match = re.match(
        rf"^({pattern})\.?(?:\s+|$)(.*)$",
        rest_stripped,
        flags=re.IGNORECASE,
    )
    if unit_match:
        einheit_roh = unit_match.group(1).lower()
        kandidat_name = unit_match.group(2).strip(" ,;:.")
        if kandidat_name:
            einheit = ALLE_EINHEITEN[einheit_roh]
            name = kandidat_name
        else:
            # Falls nur Zahl + Einheit ohne Zutatennamen dasteht
            return None, "", original_sauber, False
    else:
        name = rest_stripped.strip(" ,;:.")

    if not name:
        return None, "", original_sauber, False

    # Für saubere Summen in Basiseinheit umrechnen
    if einheit == "kg":
        menge *= 1000
        einheit = "g"
    elif einheit == "l":
        menge *= 1000
        einheit = "ml"
    elif einheit == "dl":
        menge *= 100
        einheit = "ml"
    elif einheit == "cl":
        menge *= 10
        einheit = "ml"

    return menge, einheit, name, hat_ca


def _sortier_text(s):
    s = s.lower()
    for alt, neu in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        s = s.replace(alt, neu)
    return s


def erstelle_einkaufsliste(
    ausgewaehlte_ids, rezepte_nach_id, faktor, abgehakte_ausblenden=True
):
    """Fasst Zutaten aller ausgewählten Rezepte zusammen und addiert gleiche Mengen."""
    gruppiert = {}

    for rid in ausgewaehlte_ids:
        rezept = rezepte_nach_id[rid]
        for idx, z in enumerate(rezept["zutaten"]):
            if z["ist_ueberschrift"]:
                continue

            if abgehakte_ausblenden and st.session_state.get(
                f"chk::{rid}::{idx}", False
            ):
                continue

            skaliert = skaliere_zutat(z["text"], faktor)
            menge, einheit, name, hat_ca = zerlege_zutat(skaliert)
            name_key = _normalisiere_zutat_name(name)
            schluessel = (name_key, einheit, menge is not None)

            if schluessel not in gruppiert:
                gruppiert[schluessel] = {
                    "key": f"{name_key}__{einheit}__{'q' if menge is not None else 't'}",
                    "name_key": name_key,
                    "einheit": einheit,
                    "menge": menge,
                    "hat_ca": hat_ca,
                    "display_name": name,
                    "plural_name": None,
                    "rezepte": set(),
                }
            else:
                eintrag = gruppiert[schluessel]
                if menge is not None and eintrag["menge"] is not None:
                    eintrag["menge"] += menge
                eintrag["hat_ca"] = eintrag["hat_ca"] or hat_ca

            # Pluralform merken, falls eine vorkommt (für schöne Anzeige bei Menge > 1)
            letztes_wort = name.split(" ")[-1].lower() if name else ""
            if letztes_wort in PLURAL_ZU_SINGULAR:
                gruppiert[schluessel]["plural_name"] = name

            gruppiert[schluessel]["rezepte"].add(rezept["name"])

    ergebnis = list(gruppiert.values())
    ergebnis.sort(
        key=lambda e: (
            _sortier_text(e["name_key"]),
            0 if e["menge"] is not None else 1,
            e["einheit"],
        )
    )
    return ergebnis


def formatiere_einkaufs_zeile(eintrag, mit_rezept_anzahl=True):
    """Formatiert einen zusammengefassten Einkaufslisten-Eintrag zur Anzeige."""
    menge = eintrag["menge"]
    einheit = eintrag["einheit"]
    anzahl_rezepte = len(eintrag["rezepte"])

    if menge is None:
        zeile = eintrag["display_name"]
    else:
        anzeige_menge = menge
        einheit_str = ""

        # Ab 1000 g / 1000 ml wieder übersichtlich in kg / l umrechnen
        if einheit == "g" and menge >= 1000:
            anzeige_menge = menge / 1000
            einheit_str = "kg"
        elif einheit == "ml" and menge >= 1000:
            anzeige_menge = menge / 1000
            einheit_str = "l"
        elif einheit in EINHEIT_ANZEIGE:
            singular, plural = EINHEIT_ANZEIGE[einheit]
            einheit_str = singular if 0 < menge <= 1 else plural

        zahl_str = _formatiere_zahl(anzeige_menge)
        prefix = "ca. " if eintrag["hat_ca"] else ""

        name_str = eintrag["display_name"]
        if einheit == "" and menge > 1:
            if eintrag["plural_name"]:
                name_str = eintrag["plural_name"]
            else:
                name_str = _auto_plural(name_str)

        if einheit_str:
            zeile = f"{prefix}{zahl_str} {einheit_str} {name_str}"
        else:
            zeile = f"{prefix}{zahl_str} {name_str}"

    if mit_rezept_anzahl and anzahl_rezepte > 1:
        return f"{zeile}  · {anzahl_rezepte} Rezepte"
    return zeile


def sortier_schluessel(eintrag):
    """Sortiert nach Kategorie-Reihenfolge, dann Unterkategorie, dann alphabetisch."""
    r = eintrag["rezept"]
    kat = r["kategorie"]
    if kat in BASIS_KATEGORIEN:
        kat_index = BASIS_KATEGORIEN.index(kat)
    else:
        kat_index = len(BASIS_KATEGORIEN)

    unterkat = (r["unterkategorie"] or "").lower()
    if unterkat == "standard":
        unterkat_index = 0
    elif unterkat == "exotisch":
        unterkat_index = 1
    else:
        unterkat_index = 2

    return (kat_index, unterkat_index, r["name"].lower())


def finde_zutat_match(suchwort, zutaten_liste):
    """Durchsucht nur echte Zutaten (keine Zwischenüberschriften) nach Treffern."""
    suchwort = suchwort.strip().lower()
    if not suchwort:
        return None

    echte_zutaten = [
        z["text"] for z in zutaten_liste if not z["ist_ueberschrift"]
    ]

    for zutat_zeile in echte_zutaten:
        if suchwort in zutat_zeile.lower():
            return zutat_zeile

    ignorierte_adjektive = {
        "frisch",
        "frische",
        "frischer",
        "frisches",
        "frischem",
    }

    for zutat_zeile in echte_zutaten:
        einzelwoerter = re.findall(r"\w+", zutat_zeile.lower())
        for wort in einzelwoerter:
            if len(wort) < 3:
                continue
            if "käse" in suchwort and wort in ignorierte_adjektive:
                continue
            if abs(len(suchwort) - len(wort)) > 3:
                continue

            if difflib.SequenceMatcher(None, suchwort, wort).ratio() >= 0.80:
                return zutat_zeile

    return None


def finde_rezeptname_match(suchbegriff, rezept_name):
    """Sucht nach Schlagworten im Rezeptnamen."""
    suchbegriff = suchbegriff.strip().lower()
    if not suchbegriff:
        return True

    name_lower = rezept_name.lower()
    if suchbegriff in name_lower:
        return True

    woerter = re.findall(r"\w+", name_lower)
    for wort in woerter:
        if len(wort) >= 3:
            if suchbegriff in wort or wort in suchbegriff:
                return True
            if (
                difflib.SequenceMatcher(None, suchbegriff, wort).ratio()
                >= 0.80
            ):
                return True

    return False


# --- SESSION STATE & CALLBACKS ---
if "faktor" not in st.session_state:
    st.session_state["faktor"] = 1.0

if "ausgewaehlte_rezepte" not in st.session_state:
    st.session_state["ausgewaehlte_rezepte"] = []


def faktor_aendern(delta):
    neuer_faktor = round(st.session_state["faktor"] + delta, 1)
    st.session_state["faktor"] = max(0.5, neuer_faktor)


def faktor_reset():
    st.session_state["faktor"] = 1.0


def rezept_hinzufuegen(rezept_id):
    auswahl = st.session_state["ausgewaehlte_rezepte"]
    if rezept_id not in auswahl and len(auswahl) < MAX_AUSWAHL:
        auswahl.append(rezept_id)


def rezept_entfernen(rezept_id):
    auswahl = st.session_state["ausgewaehlte_rezepte"]
    if rezept_id in auswahl:
        auswahl.remove(rezept_id)
    prefix = f"chk::{rezept_id}::"
    for key in [k for k in st.session_state.keys() if k.startswith(prefix)]:
        del st.session_state[key]
    if not auswahl:
        for key in [
            k for k in st.session_state.keys() if k.startswith("shop_chk::")
        ]:
            del st.session_state[key]


def auswahl_leeren():
    st.session_state["ausgewaehlte_rezepte"] = []
    for key in [
        k
        for k in st.session_state.keys()
        if k.startswith("chk::") or k.startswith("shop_chk::")
    ]:
        del st.session_state[key]


def filter_zuruecksetzen():
    st.session_state["kat_select"] = "Alle Kategorien"
    st.session_state["unterkat_select"] = "Alle Hauptspeisen"
    st.session_state["such_modus"] = "🥕 Nach Zutaten"
    st.session_state["zutaten_input"] = ""
    st.session_state["name_input"] = ""
    st.session_state["faktor"] = 1.0


# --- OBERFLÄCHE DER APP ---
st.title("🍽️ Mein Rezeptfinder")

standard_datei = "Rezeptesammlung_1.1.odt"

if os.path.exists(standard_datei):
    zeilen = odt_text_auslesen(standard_datei)
else:
    st.error(f"Die Datei '{standard_datei}' wurde nicht gefunden.")
    st.stop()

alle_rezepte = rezepte_parsen(zeilen)

# Eindeutige ID pro Rezept vergeben (schützt auch bei doppelten Namen)
rezepte_nach_id = {}
name_zaehler = {}
for r in alle_rezepte:
    basis = r["name"].strip()
    count = name_zaehler.get(basis, 0)
    name_zaehler[basis] = count + 1
    rid = basis if count == 0 else f"{basis}__{count}"
    r["id"] = rid
    rezepte_nach_id[rid] = r

st.session_state["ausgewaehlte_rezepte"] = [
    rid
    for rid in st.session_state["ausgewaehlte_rezepte"]
    if rid in rezepte_nach_id
]

gefundene_kategorien = sorted(list(set(r["kategorie"] for r in alle_rezepte)))
alle_kategorien_liste = ["Alle Kategorien"] + list(
    dict.fromkeys(BASIS_KATEGORIEN + gefundene_kategorien)
)

# Kopfzeile mit Rezeptanzahl links und Reset-Button rechts
col_info, col_reset = st.columns([3, 1])
with col_info:
    st.caption(f"📚 {len(alle_rezepte)} vollständige Rezepte in der Datenbank")
with col_reset:
    st.button(
        "🔄 Filter zurücksetzen",
        on_click=filter_zuruecksetzen,
        use_container_width=True,
    )

# Kategorie-Auswahl
gewaehlte_kat = st.selectbox(
    "Welche Speiseart suchst du?",
    alle_kategorien_liste,
    key="kat_select",
)

gewaehlte_unterkat = "Alle Hauptspeisen"
if gewaehlte_kat == "Hauptspeisen":
    gewaehlte_unterkat = st.selectbox(
        "Welche Art von Hauptspeise?",
        ["Alle Hauptspeisen", "Standard", "Exotisch"],
        key="unterkat_select",
    )

# Dezenter einzeiliger Zutaten-Multiplikator: Label | − | Faktor | + | ↺ 1x
m_label, m_minus, m_val, m_plus, m_reset, _ = st.columns(
    [1.35, 0.7, 0.8, 0.7, 1.05, 1.4],
    gap="small",
    vertical_alignment="center",
)
with m_label:
    st.markdown(
        "<span style='font-size:0.9rem; opacity:0.85;'>Zutaten-Faktor:</span>",
        unsafe_allow_html=True,
    )
with m_minus:
    st.button(
        "−",
        on_click=faktor_aendern,
        args=(-0.5,),
        disabled=(st.session_state["faktor"] <= 0.5),
        use_container_width=True,
        key="btn_minus",
        help="Faktor verringern (−0,5)",
    )
with m_val:
    st.markdown(
        f"<div style='text-align:center; font-size:0.95rem; font-weight:600; white-space:nowrap;'>{formatiere_faktor(st.session_state['faktor'])}</div>",
        unsafe_allow_html=True,
    )
with m_plus:
    st.button(
        "+",
        on_click=faktor_aendern,
        args=(0.5,),
        use_container_width=True,
        key="btn_plus",
        help="Faktor erhöhen (+0,5)",
    )
with m_reset:
    st.button(
        "↺ 1x",
        on_click=faktor_reset,
        disabled=(st.session_state["faktor"] == 1.0),
        use_container_width=True,
        key="btn_faktor_reset",
        help="Faktor auf 1x zurücksetzen",
    )

faktor = st.session_state["faktor"]

st.divider()

# Umschalter für Suchmodus
such_modus = st.radio(
    "Wonach möchtest du suchen?",
    ["🥕 Nach Zutaten", "📖 Nach Rezeptname"],
    horizontal=True,
    key="such_modus",
)

gesuchte_zutaten = []
gesuchter_name = ""

if such_modus == "🥕 Nach Zutaten":
    if "name_input" in st.session_state:
        st.session_state["name_input"] = ""

    zutaten_input = st.text_input(
        "Welche Zutaten hast du da? (Mit Komma trennen)",
        placeholder="z.B. Frischkäse, Tomaten, Hackfleisch",
        key="zutaten_input",
    )
    gesuchte_zutaten = [z.strip() for z in zutaten_input.split(",") if z.strip()]
else:
    if "zutaten_input" in st.session_state:
        st.session_state["zutaten_input"] = ""

    gesuchter_name = st.text_input(
        "Wie heißt das Gericht oder welches Schlagwort suchst du?",
        placeholder="z.B. Muffin, Curry, Auflauf",
        key="name_input",
    )

# --- FILTERUNG & SORTIERUNG ---
treffer = []
for rezept in alle_rezepte:
    if (
        gewaehlte_kat != "Alle Kategorien"
        and gewaehlte_kat.lower() != rezept["kategorie"].lower()
    ):
        continue

    if (
        gewaehlte_kat == "Hauptspeisen"
        and gewaehlte_unterkat != "Alle Hauptspeisen"
    ):
        if (rezept["unterkategorie"] or "").lower() != gewaehlte_unterkat.lower():
            continue

    if such_modus == "🥕 Nach Zutaten":
        gefundene_zuordnungen = []
        alle_gefunden = True

        for such_z in gesuchte_zutaten:
            match = finde_zutat_match(such_z, rezept["zutaten"])
            if match:
                skaliert = skaliere_zutat(match, faktor)
                gefundene_zuordnungen.append(f"**'{such_z}'** ➔ *{skaliert}*")
            else:
                alle_gefunden = False
                break

        if alle_gefunden:
            treffer.append(
                {"rezept": rezept, "erkannte_zutaten": gefundene_zuordnungen}
            )
    else:
        if finde_rezeptname_match(gesuchter_name, rezept["name"]):
            treffer.append({"rezept": rezept, "erkannte_zutaten": []})

treffer.sort(key=sortier_schluessel)

st.divider()
st.subheader(f"Passende Gerichte ({len(treffer)})")

if not treffer:
    st.warning("Leider kein passendes Rezept gefunden.")
else:
    for eintrag in treffer:
        r = eintrag["rezept"]
        rid = r["id"]
        kat_anzeige = (
            f"{r['kategorie']} - {r['unterkategorie']}"
            if r["unterkategorie"]
            else r["kategorie"]
        )
        with st.expander(f"🍲 {r['name']}  |  ({kat_anzeige})"):
            if eintrag["erkannte_zutaten"]:
                st.info(
                    "Erkannte Zutaten:\n\n"
                    + "\n\n".join(eintrag["erkannte_zutaten"])
                )

            zutaten_titel = (
                f"#### 🛒 Zutaten ({formatiere_faktor(faktor)}):"
                if faktor != 1.0
                else "#### 🛒 Zutaten:"
            )
            st.markdown(zutaten_titel)
            for z in r["zutaten"]:
                if z["ist_ueberschrift"]:
                    st.markdown(f"**{z['text']}**")
                else:
                    st.write(f"• {skaliere_zutat(z['text'], faktor)}")

            st.markdown("#### 👨‍🍳 Zubereitung:")
            for schritt in r["zubereitung"]:
                st.write(f"- {schritt}")

            st.divider()
            bereits_gewaehlt = rid in st.session_state["ausgewaehlte_rezepte"]
            limit_erreicht = (
                len(st.session_state["ausgewaehlte_rezepte"]) >= MAX_AUSWAHL
            )

            b_col, info_col = st.columns([1.4, 3.6], vertical_alignment="center")
            with b_col:
                st.button(
                    "✓ Ausgewählt" if bereits_gewaehlt else "+ Auswählen",
                    key=f"add_btn_{rid}",
                    on_click=rezept_hinzufuegen,
                    args=(rid,),
                    disabled=(bereits_gewaehlt or limit_erreicht),
                    use_container_width=True,
                    help=(
                        f"Maximal {MAX_AUSWAHL} Gerichte möglich"
                        if (limit_erreicht and not bereits_gewaehlt)
                        else "Dieses Gericht unten auf der Seite auswählen"
                    ),
                )
            with info_col:
                if bereits_gewaehlt:
                    st.caption("Unten auf der Seite ausgewählt.")
                elif limit_erreicht:
                    st.caption(
                        f"Maximum erreicht ({MAX_AUSWAHL}/{MAX_AUSWAHL} Gerichte ausgewählt)."
                    )

# --- AUSGEWÄHLTE GERICHTE (UNTEN AUF DER SEITE) ---
ausgewaehlte_ids = st.session_state["ausgewaehlte_rezepte"]
if ausgewaehlte_ids:
    st.divider()
    st.subheader(
        f"🍽️ Ausgewählte Gerichte ({len(ausgewaehlte_ids)}/{MAX_AUSWAHL})"
    )

    if len(ausgewaehlte_ids) >= 2:
        st.button(
            "🗑️ Clear – Alle ausgewählten Gerichte entfernen",
            on_click=auswahl_leeren,
            key="btn_clear_auswahl",
        )

    for rid in ausgewaehlte_ids:
        r = rezepte_nach_id[rid]
        kat_anzeige = (
            f"{r['kategorie']} - {r['unterkategorie']}"
            if r["unterkategorie"]
            else r["kategorie"]
        )
        with st.container(border=True):
            h_titel, h_entf = st.columns([5, 1], vertical_alignment="center")
            with h_titel:
                st.markdown(f"#### 🍲 {r['name']}  \n*{kat_anzeige}*")
            with h_entf:
                st.button(
                    "−",
                    key=f"rem_btn_{rid}",
                    on_click=rezept_entfernen,
                    args=(rid,),
                    help="Auswahl aufheben",
                    use_container_width=True,
                )

            zutaten_titel = (
                f"**Zutaten ({formatiere_faktor(faktor)}):**"
                if faktor != 1.0
                else "**Zutaten:**"
            )
            st.markdown(zutaten_titel)

            for idx, z in enumerate(r["zutaten"]):
                if z["ist_ueberschrift"]:
                    st.markdown(f"**{z['text']}**")
                else:
                    cb_key = f"chk::{rid}::{idx}"
                    zutat_text = skaliere_zutat(z["text"], faktor)
                    st.checkbox(zutat_text, key=cb_key)

            if r["zubereitung"]:
                with st.expander("👨‍🍳 Zubereitung anzeigen"):
                    for schritt in r["zubereitung"]:
                        st.write(f"- {schritt}")

    # --- GEMEINSAME EINKAUFSLISTE ---
    st.divider()
    einkauf_titel = (
        f"🛒 Gemeinsame Einkaufsliste ({formatiere_faktor(faktor)})"
        if faktor != 1.0
        else "🛒 Gemeinsame Einkaufsliste"
    )
    st.subheader(einkauf_titel)

    abgehakte_ausblenden = st.checkbox(
        "Bereits in den Rezepten abgehakte Zutaten ausblenden",
        value=True,
        key="shop_hide_checked",
    )

    einkaufsliste = erstelle_einkaufsliste(
        ausgewaehlte_ids,
        rezepte_nach_id,
        faktor,
        abgehakte_ausblenden=abgehakte_ausblenden,
    )

    if not einkaufsliste:
        st.success(
            "Alle Zutaten sind bereits abgehakt – du hast schon alles da!"
        )
    else:
        with st.container(border=True):
            kopier_zeilen = []
            for item in einkaufsliste:
                anzeige = formatiere_einkaufs_zeile(
                    item, mit_rezept_anzahl=True
                )
                st.checkbox(anzeige, key=f"shop_chk::{item['key']}")
                kopier_zeilen.append(
                    f"- {formatiere_einkaufs_zeile(item, mit_rezept_anzahl=False)}"
                )

        with st.expander("📋 Als Text zum Kopieren anzeigen"):
            st.code("\n".join(kopier_zeilen), language=None)
