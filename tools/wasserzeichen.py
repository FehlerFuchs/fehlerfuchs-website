"""Setzt das FehlerFuchs.eu-Wasserzeichen fest in die Bilder der Website.

WARUM ES DIESES WERKZEUG GIBT
=============================
Entscheidung Matthias 21.12.2026 (Chat [FF_10]): Fotos, Film-Startbilder und
App-Screenshots tragen das FehlerFuchs.eu-Logo unten rechts, fest im Bild
eingerechnet, unauffaellig. Baufreigabe 23.12.2026 (Logbuch #15413).

WOHER, WOHIN
  * Quelle:  ../medien-original/img/...   (Originale OHNE Zeichen)
             Der Ordner liegt bewusst AUSSERHALB dieses Repos: das Repo ist
             oeffentlich, die Originale sollen es nicht sein (Klick Matthias
             23.12.2026 "A: Projektordner, kein Repo").
  * Liste:   ../medien-original/_liste.txt  (eine Zeile je Bild, Pfad ab
             website/, z. B. img/3d/laterne-eule.webp). Nur was dort steht,
             bekommt ein Zeichen. Logos, Bildmarken, SVG, QR-Codes,
             Vorschaubilder fuer soziale Medien und Portraets stehen dort nicht.
  * Logo:    Markenbestand [FF_01], unveraendert (Regel M1), nur skaliert.
  * Ziel:    website/img/...  (wird ueberschrieben)

WIEDERHOLBAR
  Der Stand je Bild (Pruefsumme Quelle, Pruefsumme Ziel, Parameter) steht in
  ../medien-original/_wasserzeichen_stand.json. Ein zweiter Lauf ohne
  Aenderung schreibt nichts. Nie ein Zielbild als Quelle benutzen: das Zeichen
  wuerde doppelt eingerechnet.

AUFRUF
  py -3 tools/wasserzeichen.py            alle Bilder der Liste
  py -3 tools/wasserzeichen.py --pruefen  nur zeigen, was sich aendern wuerde
  py -3 tools/wasserzeichen.py --nur img/3d/laterne-eule.webp [--nach <ordner>]
                                         ein Bild, wahlweise in einen anderen
                                         Ordner (Vorschau, nichts im Repo)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

HIER = Path(__file__).resolve().parent
WEBSITE = HIER.parent
ORIGINALE = WEBSITE.parent / "medien-original"
LISTE = ORIGINALE / "_liste.txt"
STAND = ORIGINALE / "_wasserzeichen_stand.json"
LOGO = (
    WEBSITE.parent.parent
    / "01_Marke und Identität" / "01_Marke FehlerFuchs" / "Logos" / "00_Dachmarke"
    / "Merch-Designs" / "FehlerFuchs-eu" / "Aufkleber-Laptop"
    / "FehlerFuchs-eu_Sticker_zweizeilig_universal_4096.png"
)

# Entscheidung 21.12.2026: ca. 18 % der Bildbreite, hoechstens 160 px auf
# kleinen Bildern, ca. 70 % Deckkraft, unten rechts.
ANTEIL = 0.18
KLEIN_GRENZE = 900      # Bilder schmaler als das gelten als klein
KLEIN_MAX = 160
DECKKRAFT = 0.70
RAND = 0.025            # Abstand zu Rand und Unterkante, Anteil der Bildbreite

PARAMETER = {
    "anteil": ANTEIL, "klein_grenze": KLEIN_GRENZE, "klein_max": KLEIN_MAX,
    "deckkraft": DECKKRAFT, "rand": RAND, "fassung": 1,
}


def sha256(pfad: Path) -> str:
    h = hashlib.sha256()
    with pfad.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parameter_kennung() -> str:
    roh = json.dumps(PARAMETER, sort_keys=True) + sha256(LOGO)
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:16]


def logo_fuer(breite_bild: int, logo: Image.Image) -> Image.Image:
    breite = round(breite_bild * ANTEIL)
    if breite_bild < KLEIN_GRENZE:
        breite = min(breite, KLEIN_MAX)
    breite = max(breite, 24)
    hoehe = round(logo.height * breite / logo.width)
    klein = logo.resize((breite, hoehe), Image.LANCZOS)
    alpha = klein.getchannel("A").point(lambda a: round(a * DECKKRAFT))
    klein.putalpha(alpha)
    return klein


def zeichnen(quelle: Path, ziel: Path, logo: Image.Image) -> None:
    with Image.open(quelle) as bild:
        bild.load()
        hatte_alpha = bild.mode in ("RGBA", "LA") or "transparency" in bild.info
        icc = bild.info.get("icc_profile")
        arbeit = bild.convert("RGBA")
    zeichen = logo_fuer(arbeit.width, logo)
    rand = max(round(arbeit.width * RAND), 6)
    x = arbeit.width - zeichen.width - rand
    y = arbeit.height - zeichen.height - rand
    ebene = Image.new("RGBA", arbeit.size, (0, 0, 0, 0))
    ebene.paste(zeichen, (x, y), zeichen)
    fertig = Image.alpha_composite(arbeit, ebene)
    if not hatte_alpha:
        fertig = fertig.convert("RGB")

    ziel.parent.mkdir(parents=True, exist_ok=True)
    endung = ziel.suffix.lower()
    extra = {"icc_profile": icc} if icc else {}
    if endung == ".webp":
        fertig.save(ziel, "WEBP", quality=88, method=6, **extra)
    elif endung in (".jpg", ".jpeg"):
        fertig.convert("RGB").save(ziel, "JPEG", quality=90, optimize=True,
                                   progressive=True, **extra)
    elif endung == ".png":
        fertig.save(ziel, "PNG", optimize=True, **extra)
    else:
        raise ValueError(f"Unbekanntes Bildformat: {ziel.name}")


# Verkleinerte Fassungen fuer Galerien, aus dem FERTIGEN Bild (mit Zeichen) gerechnet:
# Quellordner -> (Zielordner, Breite in px).
VORSCHAU = {
    "img/3d/anatomie/entwurf/": ("img/3d/anatomie/vorschau/", 872),
}


def vorschau(rel: str, basis: Path, erzwingen: bool) -> bool:
    for quelle, (ziel_ordner, breite) in VORSCHAU.items():
        if not rel.startswith(quelle):
            continue
        ziel = basis / ziel_ordner / rel[len(quelle):]
        if ziel.exists() and not erzwingen:
            return False
        with Image.open(basis / rel) as bild:
            bild.load()
            hoehe = round(bild.height * breite / bild.width)
            klein = bild.convert("RGB").resize((breite, hoehe), Image.LANCZOS)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        klein.save(ziel, "WEBP", quality=82, method=6)
        return True
    return False


def liste_lesen() -> list[str]:
    zeilen = [z.strip() for z in LISTE.read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z and not z.startswith("#")]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pruefen", action="store_true")
    ap.add_argument("--nur", help="ein Bild, Pfad ab website/")
    ap.add_argument("--nach", help="Zielordner statt website/ (nur mit --nur)")
    a = ap.parse_args()

    for p in (ORIGINALE, LISTE, LOGO):
        if not p.exists():
            print(f"FEHLT: {p}", file=sys.stderr)
            return 2

    pfade = liste_lesen()
    if a.nur:
        if a.nur not in pfade:
            print(f"Nicht in der Liste: {a.nur}", file=sys.stderr)
            return 2
        pfade = [a.nur]
    if a.nach and not a.nur:
        print("--nach nur zusammen mit --nur", file=sys.stderr)
        return 2

    stand = json.loads(STAND.read_text(encoding="utf-8")) if STAND.exists() else {}
    kennung = parameter_kennung()
    with Image.open(LOGO) as l:
        logo = l.convert("RGBA")

    neu = gleich = 0
    fehlt = []
    gesamt = len(pfade)
    for nr, rel in enumerate(pfade, 1):
        if gesamt > 1:
            print(f"{nr * 100 // gesamt} %", flush=True)   # Fortschritt fuer den Aufgaben-Wrapper (W10)
        quelle = ORIGINALE / rel
        if not quelle.exists():
            fehlt.append(rel)
            continue
        ziel = (Path(a.nach) / rel) if a.nach else (WEBSITE / rel)
        q_sha = sha256(quelle)
        alt = stand.get(rel, {})
        aktuell = (
            not a.nach and ziel.exists()
            and alt.get("quelle") == q_sha and alt.get("parameter") == kennung
            and alt.get("ziel") == sha256(ziel)
        )
        if aktuell:
            gleich += 1
            if not a.pruefen and vorschau(rel, WEBSITE, False):
                print(f"Vorschau ergaenzt: {rel}")
            continue
        neu += 1
        if a.pruefen:
            print(f"wuerde schreiben: {rel}")
            continue
        zeichnen(quelle, ziel, logo)
        vorschau(rel, Path(a.nach) if a.nach else WEBSITE, True)
        if not a.nach:
            stand[rel] = {"quelle": q_sha, "ziel": sha256(ziel), "parameter": kennung}
        print(f"geschrieben: {rel}")

    if not a.pruefen and not a.nach:
        STAND.write_text(json.dumps(stand, indent=1, sort_keys=True, ensure_ascii=False)
                         + "\n", encoding="utf-8")
    print(f"Liste {len(pfade)} | neu {neu} | unveraendert {gleich} | Quelle fehlt {len(fehlt)}")
    for rel in fehlt:
        print(f"  Quelle fehlt: {rel}", file=sys.stderr)
    return 1 if fehlt else 0


if __name__ == "__main__":
    sys.exit(main())
