"""Prüft, welche Blätter tools/steckbriefe_uebernehmen.py auslässt und welche es beanstandet.

Aufruf: py -3 tools/test_steckbriefe_uebernehmen.py (Rückgabe 0 = in Ordnung).
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from steckbriefe_uebernehmen import sammle  # noqa: E402

INTERN = ["chefbuero", "code-signing", "digistore-vertriebsweg", "fehlerfuchs-eu",
          "google-play-console", "logbuch", "managed-google-play"]


def blatt(ordner, slug):
    (ordner / f"{slug}.yaml").write_text(
        f'slug: {slug}\nname: Prüfblatt\nstand: "2026-01-01"\ngeprueft_von: Test\nfassung: "1"\n',
        encoding="utf-8")


def lauf(slugs, unterordner, erlaubte):
    """Gibt je Slug (daten, Beanstandungen) zurück."""
    with tempfile.TemporaryDirectory() as tmp:
        ordner = Path(tmp)
        for slug in slugs:
            blatt(ordner, slug)
        return {d.stem: (daten, funde) for d, _, daten, funde, _ in sammle(ordner, erlaubte, unterordner)}


def main():
    fehler = 0

    def pruefe(ok, was):
        nonlocal fehler
        if not ok:
            fehler += 1
        print(("ok     " if ok else "FEHLER ") + was)

    ergebnis = lauf(INTERN, "dienste", {"lizenzserver"})
    for slug in INTERN:
        daten, funde = ergebnis[slug]
        pruefe(daten is None and not funde, f"internes Blatt wird ausgelassen und bricht nicht ab: {slug}")

    daten, funde = lauf(["neuer-dienst"], "dienste", {"lizenzserver"})["neuer-dienst"]
    pruefe(any("unbekannt" in f for f in funde), "ein neuer, unbekannter Dienst bricht weiter ab")

    daten, funde = lauf(["lizenzserver"], "dienste", {"lizenzserver"})["lizenzserver"]
    pruefe(daten is not None and not funde, "ein bekannter Dienst wird weiter gelesen")

    daten, funde = lauf(["logbuch"], "", set())["logbuch"]
    pruefe(bool(funde), "die Dienste-Ausnahme gilt nicht für ein Blatt bei den Anwendungen")

    print(f"{fehler} Fehler" if fehler else "alles in Ordnung")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
