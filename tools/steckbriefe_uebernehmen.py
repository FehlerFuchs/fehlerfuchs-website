"""Uebernimmt die eingereichten Datenschutz-Steckbriefe ins Datenmodell.

WARUM ES DIESEN SCHRITT GIBT
============================
Die Projekte reichen ihre Steckbriefe in einem Ordner AUSSERHALB beider Repos
ein. Die Website baut ausschliesslich aus website/data/src/. Dazwischen steht
dieses Werkzeug - und das ist Absicht, kein Umweg:

  * Der Einreichordner wird von vielen Projekten beschrieben. Was dort landet,
    ist Zulieferung, nicht Veroeffentlichung.
  * website/data/src/ wird von GitHub Pages ausgeliefert. Jede Zeile, die hier
    ankommt, steht danach im Netz.

Zwischen "jemand hat etwas eingereicht" und "es steht im Netz" gehoert eine
Pruefung. Diese hier.

WAS GEPRUEFT WIRD (Fund = Abbruch, es wird NICHTS kopiert)
  1. gueltiges YAML
  2. keine IP-Adresse ausser den harmlosen Schleifenadressen
  3. keine Zugangsdaten, Schluessel, Token, Passwoerter
  4. keine internen Windows-Pfade (D:\\..., C:\\...)
  5. Slug ist bekannt - Slugs werden nicht erfunden
  6. Pflichtfelder vorhanden
  7. 'stand' liegt nicht in der Zukunft
  8. keine Ersatzschreibung statt Umlaut im Fliesstext (S1, seit 24.09.2026)

Aufruf (PowerShell). 'py -3' statt 'python' - auf diesem Rechner zeigt
'python' auf den Store-Alias und laeuft ins Leere:

    cd D:\\Claude-Projekte\\FehlerFuchs\\10_WEBSEITE\\website
    py -3 tools\\steckbriefe_uebernehmen.py            # nur zeigen
    py -3 tools\\steckbriefe_uebernehmen.py --uebernehmen
    py -3 tools\\build_data.py                         # danach neu bauen
"""

import re
import sys
from datetime import date
from zeit_berlin import heute_berlin
from pathlib import Path

import yaml
from typografie import funde as typo_funde    # Regeln: tools/typografie.py (eine Quelle)

HIER = Path(__file__).resolve().parent
WEBSITE = HIER.parent
ZIEL = WEBSITE / "data" / "src" / "datenschutz"


def finde_quelle():
    """Sucht den Einreichordner an den Stellen, an denen er liegen kann.

    Der Regelfall ist der erste Kandidat. Die weiteren fangen ab, dass der
    Ordner je nach Umgebung anders eingehaengt ist - ein hart verdrahteter
    Pfad waere hier eine Fehlerquelle ohne Nutzen.
    """
    for arg in sys.argv[1:]:
        if arg.startswith("--quelle="):
            return Path(arg.split("=", 1)[1])

    kandidaten = [
        WEBSITE.parent.parent / "00-1_Produktdoku - Vertrieb und Recht",
        WEBSITE.parent.parent.parent / "FehlerFuchs" / "00-1_Produktdoku - Vertrieb und Recht",
        WEBSITE.parent.parent / "FehlerFuchs" / "00-1_Produktdoku - Vertrieb und Recht",
    ]
    for k in kandidaten:
        ordner = k / "Datenschutz-Steckbriefe"
        if ordner.is_dir():
            return ordner
    return kandidaten[0] / "Datenschutz-Steckbriefe"


QUELLE = finde_quelle()

PFLICHT = ["slug", "name", "stand", "geprueft_von", "fassung"]

IP = re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
HARMLOS = {"127.0.0.1", "0.0.0.0", "255.255.255.255"}

# Gesucht wird ein GEHEIMNIS, nicht das WORT dafuer.
#
# Erster Versuch war eine Wortliste (passwort, token, secret ...). Die hat am
# 19.07.2026 bei neun von zwanzig Dateien angeschlagen - und kein einziges Mal
# zu Recht: FuchsBau ist ein Passwortmanager, OrgaFuchs beschreibt sein
# Gruppen-Passwort, GewerbePro nennt die Felder seiner Mailkonten. Alle drei
# sagen, WAS sie speichern; keine verraet einen Wert. Eine Regel, die bei jeder
# ehrlichen Beschreibung anschlaegt, wird nach dem dritten Mal weggeklickt.
#
# Also andersherum: Es zaehlt, was wie ein Wert AUSSIEHT.
VERDAECHTIG = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "privater Schluessel (PEM)"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), "JWT"),
    # Zuweisung eines langen, zusammenhaengenden Werts: SECRET=..., token: ...
    (re.compile(r"(?i)\b(secret|token|api[-_]?key|passwor[dt]|kennwort|salt)\b"
                r"\s*[:=]\s*[\"']?[A-Za-z0-9+/_-]{16,}"), "Zuweisung eines Geheimnisses"),
    # Lange Hex-Kette. Faengt Schluessel; Pruefsummen sind hier zwar auch
    # betroffen, aber in einem Steckbrief hat beides nichts verloren.
    (re.compile(r"\b[0-9a-fA-F]{40,}\b"), "lange Hex-Kette"),
]
PFAD = re.compile(r"\b[A-Za-z]:\\\\?[A-Za-z0-9_]")

# S1 - echte Umlaute. Seit 24.09.2026 (Entscheidung Matthias): Ein Steckbrief mit
# Ersatzschreibung ("Geraet", "fuer", "Loeschen") wird NICHT uebernommen. Anlass:
# Matthias fand "gewaehlte", "Menue", "Geraet" in der AppInsight-Karte der
# oeffentlichen Datenschutzseite - dieselbe Art stand in rund zwoelf weiteren Karten,
# weil diese Pruefung fehlte. Der Text geht wortwoertlich ins Netz.
#
# Bewusst eine Liste typischer Wortstaemme statt "jedes ae/oe/ue": Neue, aktuell,
# Feuerwehr, Quelle, virtuell, Steuernummer tragen solche Folgen zu Recht.
# Geprueft wird nur Fliesstext - nicht beleg/slug (Code-Pfade, Kennungen), keine
# Datei- und Adressnamen (unterstuetzen.html), keine Kennungen mit Unterstrich,
# keine Feldnamen im Text und keine Woerter in Grossbuchstaben (dort ist SS fuer ss
# richtig: AUSSCHLIESSLICH).
_ERSATZ_STAEMME = """
geraet fuer ueber koenn moeglich muess loesch pruef waehl oeffn oeffentl aender
schluessel groess eintraeg zaehl laeuft laesst haelt traegt erhaelt ausdrueck
ausfuehr natuerl spaet taegl rueck bestaetig empfaeng aelter persoenl temporaer
faehig gefaehr gehoer gewaehr verfueg einfueh anhaeng verschluess unterstuetz
fuehr fuell laed menue schliess gemaess massnahm strasse naechst waehrend gruen
fuenf zwoelf schuetz nuetz erklaer klaer uebrig aehnl haeufig
""".split()
ERSATZ = re.compile(r"\b\w*(?:" + "|".join(sorted(set(_ERSATZ_STAEMME), key=len, reverse=True))
                    + r")\w*\b", re.IGNORECASE)
ERSATZ_ECHT = re.compile(r"(feuerwehr|steuer|quelle|aktuell|neue|virtuell|frequenz)", re.IGNORECASE)
ERSATZ_NICHT_PRUEFEN = {"beleg", "slug", "id", "kennung", "url", "adresse", "domain", "geprueft_von"}
ERSATZ_FELDNAMEN = {"uebertragungen", "auf_dem_geraet", "loeschung", "besonderheiten",
                    "vorhandener_text", "offene_fragen", "fremde_dienste", "berechtigungen"}
ERSATZ_ENTSCHAERFEN = re.compile(
    r"https?://\S+"
    r"|\S+\.(?:html?|dart|kts?|ya?ml|json|md|txt|pdf|apk|aab|exe|iss|ps1|py)\b"
    r"|\S*_\S*"
    # Seitenpfade der Website in der Form /unterstuetzen/ (seit den Adressen ohne .html;
    # Fehlalarm beim Steckbrief pdfuchsreader 1.3.0 am 30.09.2026)
    r"|/[\w./-]*/"
    # Technische Werte, die wörtlich in ASCII bleiben MÜSSEN – nur genau diese Zeichenketten,
    # nicht das Wort allgemein (26.09.2026, Rechtstext-Paket GewerbePro/Companion):
    #   GewerbePro-Geraet  fester Gerätename, den GewerbePro an den Lizenzserver sendet
    #   geraetename        Feldname in companion-hello.json (GewerbePro Companion)
    r"|GewerbePro-Geraet|\bgeraetename\b")


def ersatzschreibungen(daten):
    """Woerter mit Ersatzschreibung im Fliesstext eines Steckbriefs (S1)."""
    funde = set()

    def lauf(wert):
        if isinstance(wert, dict):
            for schluessel, inhalt in wert.items():
                if schluessel not in ERSATZ_NICHT_PRUEFEN:
                    lauf(inhalt)
        elif isinstance(wert, list):
            for inhalt in wert:
                lauf(inhalt)
        elif isinstance(wert, str):
            for wort in ERSATZ.findall(ERSATZ_ENTSCHAERFEN.sub(" ", wert)):
                if wort.isupper() or wort.lower() in ERSATZ_FELDNAMEN or ERSATZ_ECHT.search(wort):
                    continue
                funde.add(wort)

    lauf(daten)
    return sorted(funde)

def typografie_funde(daten):
    """Gerade Anführungszeichen und Bindestriche statt Gedankenstrich im Fließtext (Hinweis, kein Abbruch)."""
    treffer = []

    def lauf(wert):
        if isinstance(wert, dict):
            for schluessel, inhalt in wert.items():
                if schluessel not in ERSATZ_NICHT_PRUEFEN:
                    lauf(inhalt)
        elif isinstance(wert, list):
            for inhalt in wert:
                lauf(inhalt)
        elif isinstance(wert, str):
            treffer.extend(typo_funde(wert))

    lauf(daten)
    return treffer


# Kennungen, die es im Produktmodell (noch) nicht gibt, deren Steckbrief aber
# trotzdem gilt. Wer hier etwas eintraegt, muss sagen warum - deshalb ist der
# Grund Pflichttext und keine leere Zeichenkette.
OHNE_PRODUKTSEITE = {
    "schichtfuchs": "Auftragsarbeit fuer einen Kunden, bekommt bewusst keine "
                    "Produktseite (Entscheidung Matze 19.07.2026).",
    # einsatzfuchs, up2date und gewerbepro-companion haben seit dem 24./25.07.2026 eigene
    # Produktdateien und stehen deshalb NICHT mehr hier - sie sind ueber
    # slugs_der_website() bekannt.
}


# Steckbriefe, die die Website bewusst NICHT führt. Die Quelle in 00-1 bleibt, die Website spiegelt sie nicht.
# Wer einen Eintrag hinzufügt, nennt Datum und Grund.
AUSGENOMMEN = {
    "cleandesk": "Friedhof seit 19.10.2026; Karte und Steckbrief von der Webseite genommen am 20.10.2026 (Entscheidung Matthias).",
    "fuchsbau": "Friedhof seit 19.10.2026; Karte und Steckbrief von der Webseite genommen am 20.10.2026 (Entscheidung Matthias).",
    "up2date": "Friedhof seit 19.10.2026; Karte und Steckbrief von der Webseite genommen am 20.10.2026 (Entscheidung Matthias).",
    "einsatzfuchs": "Friedhof seit 19.10.2026; Karte und Steckbrief von der Webseite genommen am 20.10.2026 (Entscheidung Matthias).",
    "wachfuchs": "Friedhof seit 19.10.2026; Karte und Steckbrief von der Webseite genommen am 20.10.2026 (Entscheidung Matthias).",
    "dateiwaechter": "Friedhof seit 19.10.2026; Karte und Steckbrief von der Webseite genommen am 20.10.2026 (Entscheidung Matthias).",
    "dateiwaechter-mobil": "Friedhof seit 19.10.2026; Karte und Steckbrief von der Webseite genommen am 20.10.2026 (Entscheidung Matthias).",
    "coppicemail": "Produktseite und Steckbrief entfernt am 06.10.2026 (Entscheidung Matthias): dauerhaft geschlossen "
                   "seit 31.08.2026, nie veröffentlicht, also nie Nutzer.",
}


# Blätter im Unterordner Dienste\, die die Website nicht führt: interne Werkzeuge und Hausverwaltung. Keines war
# je im Webbestand (git-Verlauf, geprüft 05.12.2026, Logbuch #12257). Ohne diese Liste brach der Gesamtlauf an
# ihnen ab. Ein NEUER, unbekannter Dienst bricht weiter ab. Wird ein Blatt später veröffentlicht: hier streichen
# und den Dienst in data/src/dienste.yaml eintragen.
_INTERN = "internes Werkzeug, braucht keinen Steckbrief (ANWEISUNG_Steckbrief-Umlauf Nr. 6, 19.07.2026)"
_VERWALTUNG = "Hausverwaltung ohne eigenes Produkt, nie auf der Website"
DIENSTE_AUSGENOMMEN = {
    "chefbuero": _INTERN,
    "logbuch": _INTERN,
    "code-signing": _INTERN,
    "google-play-console": _VERWALTUNG,
    "managed-google-play": _VERWALTUNG,
    "digistore-vertriebsweg": "Verweisblatt; die Website führt den Dienst 'digistore24' in data/src/dienste.yaml",
    "fehlerfuchs-eu": "die Website selbst; ihr Datenschutztext steht in den Vorlagen (datenschutz.astro)",
}


def slugs_der_website():
    ordner = WEBSITE / "data" / "src" / "products"
    return {p.stem for p in ordner.glob("*.yaml")}


def dienst_kennungen():
    datei = WEBSITE / "data" / "src" / "dienste.yaml"
    roh = yaml.safe_load(datei.read_text(encoding="utf-8"))
    return {d["id"] for d in roh.get("dienste", [])}


def pruefe(text, daten, erlaubte_kennungen):
    """Gibt (Beanstandungen, Hinweise) zurueck.

    Beanstandung = Abbruch, es wird nichts uebernommen.
    Hinweis      = anzeigen, aber durchlassen.
    """
    funde, hinweise = [], []

    for treffer in sorted(set(IP.findall(text)) - HARMLOS):
        funde.append(f"IP-Adresse '{treffer}' - dieser Ordner wird ausgeliefert")

    for nr, zeile in enumerate(text.splitlines(), 1):
        for muster, was in VERDAECHTIG:
            if muster.search(zeile):
                funde.append(f"Zeile {nr}: {was} - {zeile.strip()[:70]}")
        if PFAD.search(zeile) and not zeile.lstrip().startswith("#"):
            hinweise.append(f"Zeile {nr}: interner Pfad - {zeile.strip()[:70]}")

    ersatz = ersatzschreibungen(daten)
    if ersatz:
        mehr = f" (+{len(ersatz) - 8} weitere)" if len(ersatz) > 8 else ""
        funde.append(f"Ersatzschreibung statt Umlaut (S1): {', '.join(ersatz[:8])}{mehr} - "
                     f"bitte mit echten Umlauten neu einreichen")

    typo = typografie_funde(daten)
    if typo:
        hinweise.append(f"Typografie: {len(typo)}x gerade Anfuehrungszeichen oder Bindestriche statt Gedankenstrich "
                        f"im Fliesstext (z. B. {typo[0]}) - die Website zeigt sie so an. Quelle berichtigen lassen, "
                        f"nicht auf der Website von Hand aendern")

    fehlt = [f for f in PFLICHT if not daten.get(f)]
    if fehlt:
        funde.append(f"Pflichtfelder fehlen: {', '.join(fehlt)}")

    kennung = daten.get("slug")
    if kennung and kennung not in erlaubte_kennungen:
        if kennung in OHNE_PRODUKTSEITE:
            hinweise.append(f"keine Produktdatei: {OHNE_PRODUKTSEITE[kennung]}")
        else:
            funde.append(
                f"Kennung '{kennung}' ist unbekannt. Slugs werden nicht erfunden - "
                f"entweder einschreiben oder in OHNE_PRODUKTSEITE begruenden."
            )

    stand = str(daten.get("stand", ""))
    if stand > heute_berlin().isoformat():
        funde.append(f"'stand' liegt in der Zukunft ({stand})")

    return funde, hinweise


def sammle(ordner, erlaubte, unterordner=""):
    ergebnis = []
    if not ordner.is_dir():
        return ergebnis
    for datei in sorted(ordner.glob("*.yaml")):
        # Zulieferungen zu fremden Slugs gehoeren NIE ins Datenmodell. Sie sind
        # Rohmaterial fuer den Eigentuemer, nicht die gueltige Fassung - und sie
        # tragen denselben Slug, wuerden die echte Datei also verdraengen.
        # Aufgefallen am 19.07.2026: Eine solche Datei stand im Uebernahmeplan.
        if "_HINWEIS_" in datei.name:
            ergebnis.append((datei, unterordner, None, [],
                             ["Zulieferung, noch nicht eingearbeitet - wird nicht "
                              "uebernommen. Nach dem Einarbeiten nach _erledigt\\ legen."]))
            continue
        ausgenommen = DIENSTE_AUSGENOMMEN if unterordner == "dienste" else AUSGENOMMEN
        if datei.stem in ausgenommen:
            ergebnis.append((datei, unterordner, None, [],
                             ["nicht gespiegelt: " + ausgenommen[datei.stem]]))
            continue
        text = datei.read_text(encoding="utf-8")
        try:
            daten = yaml.safe_load(text)
        except yaml.YAMLError as e:
            ergebnis.append((datei, unterordner, None, [f"kein gueltiges YAML: {e}"], []))
            continue
        if not isinstance(daten, dict):
            ergebnis.append((datei, unterordner, None, ["kein YAML-Mapping"], []))
            continue
        funde, hinweise = pruefe(text, daten, erlaubte)
        ergebnis.append((datei, unterordner, daten, funde, hinweise))
    return ergebnis


def main():
    uebernehmen = "--uebernehmen" in sys.argv
    # --nur=<slug>: uebernimmt AUSSCHLIESSLICH diesen einen Steckbrief. Gedacht
    # fuer den Fall, dass im Modell schon eine bearbeitete Fassung liegt, die
    # der Umlauf-Stand ueberschreiben wuerde. Ohne den Filter uebernimmt
    # --uebernehmen jede Abweichung - und laesst still eine Aenderung fallen,
    # die im Modell absichtlich anders ist.
    nur = None
    for arg in sys.argv[1:]:
        if arg.startswith("--nur="):
            nur = arg.split("=", 1)[1].strip()

    if not QUELLE.is_dir():
        print(f"\nEinreichordner nicht gefunden:\n  {QUELLE}\n")
        return 1

    anwendungen = sammle(QUELLE, slugs_der_website())
    dienste = sammle(QUELLE / "Dienste", dienst_kennungen(), "dienste")
    alle = anwendungen + dienste
    # Ein gezielter Lauf darf nur den angeforderten Steckbrief prüfen. Zuvor
    # wurde erst der gesamte Eingang validiert und `--nur` viel später auf die
    # Kopierliste angewandt; dadurch blockierten fremde Zulieferungen selbst
    # eine isolierte, bereits geprüfte Übernahme.
    if nur:
        alle = [x for x in alle if x[0].stem == nur]

    if not alle:
        zusatz = f" fuer --nur={nur}" if nur else ""
        print(f"\nKeine Steckbriefe{zusatz} im Einreichordner.\n")
        return 1

    beanstandet = [x for x in alle if x[3]]
    mit_hinweis = [x for x in alle if x[4] and not x[3]]

    print()
    print(f"  {len(anwendungen)} Anwendungen, {len(dienste)} Dienste")
    print(f"  Quelle: {QUELLE}")
    print(f"  Ziel:   {ZIEL}")
    print()

    for datei, _, _, _, hinweise in mit_hinweis:
        print(f"  Hinweis zu {datei.name}")
        for h in hinweise:
            print(f"      {h}")
    if mit_hinweis:
        print()

    if beanstandet:
        for datei, _, _, funde, _ in beanstandet:
            print(f"  {datei.name}")
            for f in funde:
                print(f"      {f}")
            print()
        print(f"{len(beanstandet)} Datei(en) beanstandet. Es wurde NICHTS uebernommen.\n")
        return 1

    # ---- Was wuerde sich aendern? ------------------------------------------
    neu, geaendert, gleich = [], [], []
    for datei, unter, daten, _, _ in alle:
        if daten is None:
            continue
        ziel = (ZIEL / unter / datei.name) if unter else (ZIEL / datei.name)
        if not ziel.exists():
            neu.append((datei, ziel))
        elif ziel.read_text(encoding="utf-8") != datei.read_text(encoding="utf-8"):
            geaendert.append((datei, ziel))
        else:
            gleich.append((datei, ziel))

    if nur:
        print(f"  --nur={nur}: genau dieser Steckbrief wurde geprüft.")
        print()

    for bezeichnung, liste in (("NEU", neu), ("GEAENDERT", geaendert)):
        for quelle, _ in liste:
            print(f"  {bezeichnung:10} {quelle.name}")
    if gleich:
        print(f"  {'unveraendert':10} {len(gleich)} Datei(en)")
    print()

    if not uebernehmen:
        if neu or geaendert:
            print("Alles sauber. Uebernehmen mit:")
            print("  py -3 tools\\steckbriefe_uebernehmen.py --uebernehmen\n")
        else:
            print("Alles sauber, nichts zu tun.\n")
        return 0

    for quelle, ziel in neu + geaendert:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(quelle.read_text(encoding="utf-8"), encoding="utf-8")

    print(f"Uebernommen: {len(neu)} neu, {len(geaendert)} geaendert.")
    print("Jetzt neu bauen:  py -3 tools\\build_data.py\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
