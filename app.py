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


def skaliere_zutat(zeile, faktor):
    """Multipliziert Zahlen/Brüche am Anfang einer Zutatenzeile mit dem gewählten Faktor."""
    if faktor == 1:
        return zeile

    # Unicode-Brüche durch normale Brüche ersetzen
    bruch_map = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3"}
    text = zeile
    for symbol, ersatz in bruch_map.items():
        text = text.replace(symbol, ersatz)

    # Sucht nach Zahl, Kommazahl oder Bruch am Anfang der Zeile (z.B. "200g", "1,5 EL", "1/2 TL")
    muster = r"^(\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?)"
    match = re.match(muster, text.strip())
    if not match:
        return zeile

    roh_zahl = match.group(1).strip()
    try:
        if "/" in roh_zahl:
            zaehler, nenner = roh_zahl.split("/")
            wert = float(zaehler.strip()) / float(nenner.strip())
        else:
            wert = float(roh_zahl.replace(",", "."))
    except ValueError:
        return zeile

    neuer_wert = wert * faktor
    # Schöne Formatierung: ganze Zahlen ohne .0, sonst maximal 2 Nachkommastellen mit Komma
    if neuer_wert.is_integer():
        zahl_str = str(int(neuer_wert))
    else:
        zahl_str = f"{neuer_wert:.2f}".rstrip("0").rstrip(".").replace(".", ",")

    rest = text.strip()[match.end() :]
    return f"{zahl_str}{rest}"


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

    ignorierte_adjektive = {"frisch", "frische", "frischer", "frisches", "frischem"}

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
            if difflib.SequenceMatcher(None, suchbegriff, wort).ratio() >= 0.80:
                return True

    return False


# --- OBERFLÄCHE DER APP ---
st.title("🍽️ Mein Rezeptfinder")

# Standardwert für den Portionen-Multiplikator initialisieren
if "faktor" not in st.session_state:
    st.session_state["faktor"] = 1


def filter_zuruecksetzen():
    st.session_state["kat_select"] = "Alle Kategorien"
    st.session_state["unterkat_select"] = "Alle Hauptspeisen"
    st.session_state["such_modus"] = "🥕 Nach Zutaten"
    st.session_state["zutaten_input"] = ""
    st.session_state["name_input"] = ""
    st.session_state["faktor"] = 1


standard_datei = "Rezeptesammlung_1.1.odt"

if os.path.exists(standard_datei):
    zeilen = odt_text_auslesen(standard_datei)
else:
    st.error(f"Die Datei '{standard_datei}' wurde nicht gefunden.")
    st.stop()

alle_rezepte = rezepte_parsen(zeilen)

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

# Filter + Mengen-Multiplikator (komplett per Klick bedienbar)
col_kat, col_mult = st.columns([2, 1])

with col_kat:
    gewaehlte_kat = st.selectbox(
        "Welche Speiseart suchst du?",
        alle_kategorien_liste,
        key="kat_select",
    )

with col_mult:
    st.caption("Zutaten-Faktor (Portionen)")
    m_minus, m_val, m_plus = st.columns([1, 1.4, 1])
    with m_minus:
        if st.button("➖", use_container_width=True, key="btn_minus"):
            if st.session_state["faktor"] > 1:
                st.session_state["faktor"] -= 1
    with m_val:
        st.markdown(
            f"<div style='text-align:center; font-size:1.25rem; font-weight:700; padding-top:4px;'>{st.session_state['faktor']}x</div>",
            unsafe_allow_html=True,
        )
    with m_plus:
        if st.button("➕", use_container_width=True, key="btn_plus"):
            st.session_state["faktor"] += 1

faktor = st.session_state["faktor"]

gewaehlte_unterkat = "Alle Hauptspeisen"
if gewaehlte_kat == "Hauptspeisen":
    gewaehlte_unterkat = st.selectbox(
        "Welche Art von Hauptspeise?",
        ["Alle Hauptspeisen", "Standard", "Exotisch"],
        key="unterkat_select",
    )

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

# Sortierung anwenden (Kategorie -> Unterkategorie -> Alphabetisch)
treffer.sort(key=sortier_schluessel)

st.divider()
st.subheader(f"Passende Gerichte ({len(treffer)})")

if not treffer:
    st.warning("Leider kein passendes Rezept gefunden.")
else:
    for eintrag in treffer:
        r = eintrag["rezept"]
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
                f"#### 🛒 Zutaten (×{faktor}):" if faktor > 1 else "#### 🛒 Zutaten:"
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
