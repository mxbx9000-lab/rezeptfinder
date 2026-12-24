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
def rezepte_parsen(zeilen):
    """Sortiert den Text in Kategorien, Rezepte, Zutaten (inkl. Zwischenüberschriften) und Zubereitung."""
    # Exakte Kategorien aus deinem Inhaltsverzeichnis
    kategorien_liste = [
        "Delikatessen",
        "Kleine Gerichte",
        "Party Gerichte",
        "Hauptspeisen",
        "Dessert",
    ]
    # Unterkategorien, die nicht als Rezeptname gewertet werden sollen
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

        # Sobald das erste Rezept mit "Zutaten:" startet, endet das Inhaltsverzeichnis.
        # Wichtig: Die Zeile direkt davor (i - 1) ist schon der erste Rezepttitel!
        if i + 1 < len(zeilen) and zeilen[i + 1]["text"].lower().startswith(
            "zutaten:"
        ):
            break

        # Prüfen, ob es eine Hauptkategorie ist
        matched_kat = next(
            (k for k in kategorien_liste if k.lower() == z.lower()), None
        )
        if matched_kat:
            aktuelle_kat = matched_kat
            aktuelle_unterkat = (
                None  # Unterkategorie zurücksetzen bei neuer Hauptkategorie
            )
        # Prüfen, ob es eine Unterkategorie ("Standard" / "exotisch") ist
        elif z.lower() in unterkategorien:
            aktuelle_unterkat = z.capitalize()
        elif z.lower() != "rezepte":
            # Optional: Unterkategorie mit anhängen, z.B. "Hauptspeisen (Exotisch)"
            if aktuelle_unterkat:
                kategorie_zuordnung[z.lower()] = (
                    f"{aktuelle_kat} ({aktuelle_unterkat})"
                )
            else:
                kategorie_zuordnung[z.lower()] = aktuelle_kat

    # 2. Eigentliche Rezepte auslesen
    for i, eintrag in enumerate(zeilen):
        zeile = eintrag["text"]
        ist_liste = eintrag["ist_liste"]

        if zeile.lower().startswith("zutaten:"):
            rezept_name = zeilen[i - 1]["text"]
            kat = kategorie_zuordnung.get(rezept_name.lower(), "Allgemein")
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

    # Zwischenüberschriften bei der Suche ignorieren
    echte_zutaten = [
        z["text"] for z in zutaten_liste if not z["ist_ueberschrift"]
    ]

    for zutat_zeile in echte_zutaten:
        if suchwort in zutat_zeile.lower():
            return zutat_zeile

    for zutat_zeile in echte_zutaten:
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

with st.expander("📂 Rezeptdatei aktualisieren / hochladen"):
    hochgeladene_datei = st.file_uploader(
        "Wähle eine neue .odt Datei aus", type=["odt"]
    )

# HIER DEINEN DATEINAMEN PRÜFEN:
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
verfuegbare_kategorien = ["Alle Kategorien"] + sorted(
    list(set(r["kategorie"] for r in alle_rezepte))
)

st.caption(f"📚 {len(alle_rezepte)} vollständige Rezepte in der Datenbank")

gewaehlte_kat = st.selectbox("Welche Speiseart suchst du?", verfuegbare_kategorien)

zutaten_input = st.text_input(
    "Welche Zutaten hast du da? (Mit Komma trennen)",
    placeholder="z.B. Käse, Tomaten, Hackfleisch",
)
gesuchte_zutaten = [z.strip() for z in zutaten_input.split(",") if z.strip()]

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

st.divider()
st.subheader(f"Passende Gerichte ({len(treffer)})")

if not treffer:
    st.warning("Leider kein passendes Rezept gefunden.")
else:
    for eintrag in treffer:
        r = eintrag["rezept"]
        with st.expander(f"🍲 {r['name']}  |  ({r['kategorie']})"):
            if eintrag["erkannte_zutaten"]:
                st.info(
                    "Erkannte Zutaten:\n\n"
                    + "\n\n".join(eintrag["erkannte_zutaten"])
                )

            st.markdown("#### 🛒 Zutaten:")
            for z in r["zutaten"]:
                if z["ist_ueberschrift"]:
                    # Zwischenüberschriften fett und leicht abgesetzt darstellen
                    st.markdown(f"**{z['text']}**")
                else:
                    st.write(f"• {z['text']}")

            st.markdown("#### 👨‍🍳 Zubereitung:")
            for schritt in r["zubereitung"]:
                st.write(f"- {schritt}")
