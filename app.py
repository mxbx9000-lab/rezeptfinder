import difflib
import os
import re
import xml.etree.ElementTree as ET
import zipfile
import streamlit as st

st.set_page_config(page_title="Mein Rezeptfinder", page_icon="🍽️")

def odt_text_auslesen(datei_quelle):
    """Liest Text aus einer .odt-Datei und erkennt, ob eine Zeile ein Listenpunkt ist."""
    with zipfile.ZipFile(datei_quelle, "r") as odt:
        xml_content = odt.read("content.xml")

    tree = ET.fromstring(xml_content)
    # Eltern-Kind-Beziehungen merken, um Aufzählungspunkte (<text:list-item>) zu erkennen
    eltern_map = {c: p for p in tree.iter() for c in p}

    zeilen = []
    for elem in tree.iter():
        if elem.tag.endswith("}p") or elem.tag.endswith("}h"):
            text = "".join(elem.itertext()).strip()
            if not text:
                continue

            # Prüfen, ob der Absatz innerhalb eines Aufzählungspunkts liegt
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
    """Findet die Kategorie auch bei kleinen Schreibunterschieden (Singular/Plural, Bindestriche)."""
    name_clean = rezept_name.strip().lower()
    if name_clean in kategorie_zuordnung:
        return kategorie_zuordnung[name_clean]

    # Spezialfälle aus deiner Datei abfangen
    if "avocado" in name_clean and "bagel" in name_clean:
        return ("Kleine Gerichte", None)

    # Ähnlichkeit prüfen (z. B. Burrito <-> Burritos, Nachoblech <-> Nacho-Blech)
    beste_uebereinstimmung = difflib.get_close_matches(
        name_clean, kategorie_zuordnung.keys(), n=1, cutoff=0.75
    )
    if beste_uebereinstimmung:
        return kategorie_zuordnung[beste_uebereinstimmung[0]]

    return ("Allgemein", None)


def rezepte_parsen(zeilen):
    """Sortiert den Text in Kategorien, Unterkategorien, Rezepte, Zutaten und Zubereitung."""
    kategorien_liste = [
        "Delikatessen",
        "Kleine Gerichte",
        "Party Gerichte",
        "Hauptspeisen",
        "Dessert",
    ]
    unterkategorien = ["standard", "exotisch"]

    rezepte = []
    aktuelles_rezept = None
    modus = None

    # Speichert zu jedem Gericht ein Tupel: (Hauptkategorie, Unterkategorie)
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
            (k for k in kategorien_liste if k.lower() == z.lower()), None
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

def finde_zutat_match(suchwort, zutaten_liste):
    """Durchsucht nur echte Zutaten (keine Zwischenüberschriften) nach Treffern."""
    suchwort = suchwort.strip().lower()
    if not suchwort:
        return None

    echte_zutaten = [
        z["text"] for z in zutaten_liste if not z["ist_ueberschrift"]
    ]

    # 1. Direkter Treffer (z.B. "frischkäse" in "200g Frischkäse")
    for zutat_zeile in echte_zutaten:
        if suchwort in zutat_zeile.lower():
            return zutat_zeile

    # 2. Unscharfe Suche (für kleine Tippfehler wie "Tomate" <-> "Tomaten")
    # Adjektive wie "frisch" ausklammern, wenn nach etwas Spezifischem wie "Frischkäse" gesucht wird
    ignorierte_adjektive = {"frisch", "frische", "frischer", "frisches", "frischem"}

    for zutat_zeile in echte_zutaten:
        einzelwoerter = re.findall(r"\w+", zutat_zeile.lower())
        for wort in einzelwoerter:
            if len(wort) < 3:
                continue
            # Verhindert, dass "Frischkäse" auf "frischer (Spinat)" matcht
            if "käse" in suchwort and wort in ignorierte_adjektive:
                continue
            # Verhindert falsche Treffer bei stark unterschiedlicher Wortlänge (z.B. 11 vs. 6 Buchstaben)
            if abs(len(suchwort) - len(wort)) > 3:
                continue

            aehnlichkeit = difflib.SequenceMatcher(
                None, suchwort, wort
            ).ratio()
            if aehnlichkeit >= 0.80:
                return zutat_zeile

    return None


def finde_rezeptname_match(suchbegriff, rezept_name):
    """Sucht nach Schlagworten im Rezeptnamen (inkl. Bindestrich-Wörter & Singular/Plural)."""
    suchbegriff = suchbegriff.strip().lower()
    if not suchbegriff:
        return True

    name_lower = rezept_name.lower()

    # 1. Direkter Teilstring-Treffer (findet "Muffin" in "Kartoffel Muffins" und "Schoko-Muffins")
    if suchbegriff in name_lower:
        return True

    # 2. Einzelne Wörter (auch durch Bindestrich getrennte) prüfen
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

# Funktion zum Zurücksetzen aller Filter
def filter_zuruecksetzen():
    st.session_state["kat_select"] = "Alle Kategorien"
    st.session_state["unterkat_select"] = "Alle Hauptspeisen"
    st.session_state["such_modus"] = "🥕 Nach Zutaten"
    st.session_state["zutaten_input"] = ""
    st.session_state["name_input"] = ""

with st.expander("📂 Rezeptdatei aktualisieren / hochladen"):
    hochgeladene_datei = st.file_uploader(
        "Wähle eine neue .odt Datei aus", type=["odt"]
    )

standard_datei = "Rezeptesammlung_1.1.odt"

if hochgeladene_datei is not None:
    zeilen = odt_text_auslesen(hochgeladene_datei)
    st.success("Neue Datei erfolgreich geladen!")
elif os.path.exists(standard_datei):
    zeilen = odt_text_auslesen(standard_datei)
else:
    st.error(
        f"Die Datei '{standard_datei}' wurde nicht gefunden. Bitte lade sie oben hoch!"
    )
    st.stop()

alle_rezepte = rezepte_parsen(zeilen)

basis_kategorien = [
    "Delikatessen",
    "Kleine Gerichte",
    "Party Gerichte",
    "Hauptspeisen",
    "Dessert",
]
gefundene_kategorien = sorted(list(set(r["kategorie"] for r in alle_rezepte)))
alle_kategorien_liste = ["Alle Kategorien"] + list(
    dict.fromkeys(basis_kategorien + gefundene_kategorien)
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
    st.caption("🟢 **Aktiver Filter:** Zutatensuche")
    if "name_input" in st.session_state:
        st.session_state["name_input"] = ""

    zutaten_input = st.text_input(
        "Welche Zutaten hast du da? (Mit Komma trennen)",
        placeholder="z.B. Frischkäse, Tomaten, Hackfleisch",
        key="zutaten_input",
    )
    gesuchte_zutaten = [z.strip() for z in zutaten_input.split(",") if z.strip()]
else:
    st.caption("🟢 **Aktiver Filter:** Rezeptnamen-Suche")
    if "zutaten_input" in st.session_state:
        st.session_state["zutaten_input"] = ""

    gesuchter_name = st.text_input(
        "Wie heißt das Gericht oder welches Schlagwort suchst du?",
        placeholder="z.B. Muffin, Curry, Auflauf",
        key="name_input",
    )

# --- FILTERUNG ---
treffer = []
for rezept in alle_rezepte:
    # 1. Nach Hauptkategorie filtern
    if (
        gewaehlte_kat != "Alle Kategorien"
        and gewaehlte_kat.lower() != rezept["kategorie"].lower()
    ):
        continue

    # 2. Nach Unterkategorie filtern
    if (
        gewaehlte_kat == "Hauptspeisen"
        and gewaehlte_unterkat != "Alle Hauptspeisen"
    ):
        if (rezept["unterkategorie"] or "").lower() != gewaehlte_unterkat.lower():
            continue

    # 3. Entweder nach Zutaten ODER nach Rezeptname filtern
    if such_modus == "🥕 Nach Zutaten":
        gefundene_zuordnungen = []
        alle_gefunden = True

        for such_z in gesuchte_zutaten:
            match = finde_zutat_match(such_z, rezept["zutaten"])
            if match:
                gefundene_zuordnungen.append(f"**'{such_z}'** ➔ *{match}*")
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

            st.markdown("#### 🛒 Zutaten:")
            for z in r["zutaten"]:
                if z["ist_ueberschrift"]:
                    st.markdown(f"**{z['text']}**")
                else:
                    st.write(f"• {z['text']}")

            st.markdown("#### 👨‍🍳 Zubereitung:")
            for schritt in r["zubereitung"]:
                st.write(f"- {schritt}")


