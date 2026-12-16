import difflib
import os
import re
import xml.etree.ElementTree as ET
import zipfile
import streamlit as st

# Seiten-Einstellungen für Handy-Optik
st.set_page_config(page_title="Mein Rezeptfinder", page_icon="🍽️")


def odt_text_auslesen(datei_quelle):
    """Liest den Text aus einer .odt-Datei (funktioniert mit Dateipfad und Upload)."""
    with zipfile.ZipFile(datei_quelle, "r") as odt:
        xml_content = odt.read("content.xml")

    tree = ET.fromstring(xml_content)
    zeilen = []
    for elem in tree.iter():
        if elem.tag.endswith("}p") or elem.tag.endswith("}h"):
            text = "".join(elem.itertext()).strip()
            if text:
                zeilen.append(text)
    return zeilen


def rezepte_parsen(zeilen):
    """Sortiert den Text in Kategorien, Rezepte, Zutaten und Zubereitung."""
    kategorien_liste = [
        "Delikatessen",
        "Kleine und Partygerichte",
        "Hauptspeisen",
        "Dessert",
    ]
    rezepte = []
    aktuelles_rezept = None
    modus = None

    kategorie_zuordnung = {}
    aktuelle_kat = "Allgemein"
    for z in zeilen:
        if any(k.lower() in z.lower() for k in kategorien_liste) and len(z) < 40:
            aktuelle_kat = z
        elif z == "Zutaten:":
            break
        else:
            kategorie_zuordnung[z.lower()] = aktuelle_kat

    for i, zeile in enumerate(zeilen):
        if zeile.lower().startswith("zutaten:"):
            rezept_name = zeilen[i - 1]
            kat = kategorie_zuordnung.get(rezept_name.lower(), "Hauptspeisen")
            aktuelles_rezept = {
                "name": rezept_name,
                "kategorie": kat,
                "zutaten": [],
                "zubereitung": [],
            }
            rezepte.append(aktuelles_rezept)
            modus = "zutaten"
        elif zeile.lower().startswith("zubereitung:"):
            modus = "zubereitung"
        elif aktuelles_rezept is not None:
            if i + 1 < len(zeilen) and zeilen[i + 1].lower().startswith(
                "zutaten:"
            ):
                modus = None
                continue
            if modus == "zutaten":
                aktuelles_rezept["zutaten"].append(zeile)
            elif modus == "zubereitung":
                aktuelles_rezept["zubereitung"].append(zeile)

    return [r for r in rezepte if len(r["zutaten"]) > 0]


def finde_zutat_match(suchwort, zutaten_liste):
    """Prüft auf Teilwörter oder Tippfehler in den Zutaten."""
    suchwort = suchwort.strip().lower()
    if not suchwort:
        return None

    for zutat_zeile in zutaten_liste:
        if suchwort in zutat_zeile.lower():
            return zutat_zeile

    for zutat_zeile in zutaten_liste:
        einzelwoerter = re.findall(r"\w+", zutat_zeile.lower())
        for wort in einzelwoerter:
            if len(wort) >= 3:
                aehnlichkeit = difflib.SequenceMatcher(
                    None, suchwort, wort
                ).ratio()
                if aehnlichkeit >= 0.75:
                    return zutat_zeile

    return None


# --- OBERFLÄCHE DER APP ---
st.title("🍽️ Mein Rezeptfinder")

# Option: Neue Datei direkt am Handy hochladen (überschreibt temporär die Standarddatei)
with st.expander("📂 Rezeptdatei aktualisieren / hochladen"):
    hochgeladene_datei = st.file_uploader(
        "Wähle eine neue .odt Datei aus", type=["odt"]
    )

standard_datei = "Rezeptesammlung_1.1.odt"

# Prüfen, ob eine Datei hochgeladen wurde oder die Standarddatei existiert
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
verfuegbare_kategorien = ["Alle Kategorien"] + sorted(
    list(set(r["kategorie"] for r in alle_rezepte))
)

st.caption(f"📚 {len(alle_rezepte)} vollständige Rezepte in der Datenbank")

# 1. Kategorie-Auswahl (Dropdown statt Nummer)
gewaehlte_kat = st.selectbox("Welche Speiseart suchst du?", verfuegbare_kategorien)

# 2. Zutaten-Eingabe
zutaten_input = st.text_input(
    "Welche Zutaten hast du da? (Mit Komma trennen)",
    placeholder="z.B. Käse, Tomaten, Hackfleisch",
)
gesuchte_zutaten = [z.strip() for z in zutaten_input.split(",") if z.strip()]

# 3. Filtern
treffer = []
for rezept in alle_rezepte:
    if (
        gewaehlte_kat != "Alle Kategorien"
        and gewaehlte_kat.lower() != rezept["kategorie"].lower()
    ):
        continue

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

# 4. Ergebnisse anzeigen (Ausklappbare Karten statt Nummern-Auswahl)
st.divider()
st.subheader(f"Passende Gerichte ({len(treffer)})")

if not treffer:
    st.warning("Leider kein passendes Rezept gefunden.")
else:
    for eintrag in treffer:
        r = eintrag["rezept"]
        # Ausklappbare Box für jedes Gericht (drauftippen öffnet das Rezept)
        with st.expander(f"🍲 {r['name']}  |  ({r['kategorie']})"):
            # Zeigt an, welche Zutaten erkannt wurden
            if eintrag["erkannte_zutaten"]:
                st.info(
                    "Erkannte Zutaten:\n\n"
                    + "\n\n".join(eintrag["erkannte_zutaten"])
                )

            st.markdown("#### 🛒 Zutaten:")
            for z in r["zutaten"]:
                st.write(f"• {z}")

            st.markdown("#### 👨‍🍳 Zubereitung:")
            for schritt in r["zubereitung"]:
                st.write(f"- {schritt}")

