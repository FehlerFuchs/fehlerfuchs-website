"""Meldet geänderte Seiten nach dem Deploy über IndexNow an Suchmaschinen (Bing und andere).

Entscheidung Matthias vom 01.01.2027 (LogBuch #16971, S1). Google nutzt das Verfahren nicht.

ZWEI SCHRITTE, weil der Vergleich VOR dem Deploy und die Meldung DANACH laufen muss:

  --ermitteln <dist>   vergleicht den neuen Bau mit den Seiten, die gerade online stehen,
                       und gibt {"key": ..., "adressen": [...]} aus. Mit --ausgabe=<Datei>
                       zusätzlich als Zeile "meldung=..." (GITHUB_OUTPUT).
  --senden             liest dieses JSON aus der Umgebungsvariable MELDUNG, prüft, dass die
                       Schlüsseldatei online steht, und meldet die Adressen.

WAS ÜBERTRAGEN WIRD: nur Adressen aus der Sitemap (öffentlich), der Hostname und der
Schlüssel. Der Schlüssel ist KEIN Geheimnis: Er steht als <schlüssel>.txt im Netz und belegt
nur, dass die Meldung vom Betreiber der Domain kommt. Er liegt in astro/public/.

WAS ALS GEÄNDERT GILT: Titel, Beschreibung, strukturierte Daten, Bildtexte und sichtbarer Text.
Nicht: Gestaltung, Skripte und die Zeile "Zuletzt erzeugt", sonst wäre jeden Tag alles neu.

Ein Fehler hier hält nie einen Deploy auf (der Ablauf setzt continue-on-error).
"""

import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

HOST = "fehlerfuchs.eu"
BASIS = f"https://{HOST}"
ZIELADRESSE = "https://api.indexnow.org/indexnow"
KENNUNG = {"User-Agent": "website-deploy"}


def hole(adresse):
    """(Status, Inhalt); Status 0 heißt: nicht erreichbar."""
    try:
        with urllib.request.urlopen(urllib.request.Request(adresse, headers=KENNUNG), timeout=30) as a:
            return a.status, a.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as f:
        return f.code, ""
    except OSError:
        return 0, ""


def kern(seite):
    """Der Teil einer Seite, der für Suchmaschinen zählt."""
    teile = re.findall(r'(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>', seite)
    teile += re.findall(r'(?is)<meta[^>]*name="description"[^>]*>', seite)
    teile += re.findall(r'(?is)\salt="([^"]*)"', seite)
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", seite)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"Zuletzt erzeugt: \d{1,2}\. \w+ \d{4}", "", text)
    return "\n".join(teile) + "\n" + text.strip()


def erlaubt(adresse):
    """Nur einfache, öffentliche Adressen der eigenen Domain."""
    t = urlsplit(adresse)
    return (t.scheme == "https" and t.netloc == HOST and not t.query and not t.fragment
            and not t.path.startswith("/werkstatt"))


def sitemap(xml):
    return [a for a in re.findall(r"<loc>([^<]+)</loc>", xml) if erlaubt(a)]


def finde_schluessel(dist):
    """Die Schlüsseldatei heißt wie ihr Inhalt. Genau eine muss es geben."""
    treffer = [d for d in Path(dist).glob("*.txt")
               if re.fullmatch(r"[0-9a-f]{32}", d.stem) and d.read_text("utf-8").strip() == d.stem]
    if len(treffer) != 1:
        raise SystemExit(f"IndexNow: {len(treffer)} Schlüsseldateien im Bau, erwartet genau eine")
    return treffer[0].stem


def ermittle(dist, hole=hole):
    dist = Path(dist)
    key = finde_schluessel(dist)
    neu = sitemap((dist / "sitemap.xml").read_text("utf-8"))

    def pruefe(adresse):
        pfad = urlsplit(adresse).path
        datei = dist / pfad.lstrip("/")
        if pfad.endswith("/"):
            datei = datei / "index.html"
        seite = datei.read_text("utf-8")
        if re.search(r'(?i)<meta[^>]*name="robots"[^>]*noindex', seite):
            return None
        status, alt = hole(adresse)
        if status == 404:
            return adresse                      # neue Seite
        if status != 200:
            print(f"  nicht verglichen (HTTP {status}): {adresse}", file=sys.stderr)
            return None
        return adresse if kern(alt) != kern(seite) else None

    with ThreadPoolExecutor(8) as p:
        adressen = [a for a in p.map(pruefe, neu) if a]
    status, alt = hole(f"{BASIS}/sitemap.xml")
    if status == 200:                           # weggefallene Seiten ebenfalls melden
        adressen += [a for a in sitemap(alt) if a not in neu]
    return {"key": key, "adressen": adressen}


def sende(meldung, hole=hole, ziel=ZIELADRESSE):
    key = meldung["key"]
    adressen = [a for a in meldung["adressen"] if erlaubt(a)]
    if not adressen:
        print("IndexNow: keine geänderte Seite, nichts gemeldet")
        return 0
    if not re.fullmatch(r"[0-9a-f]{32}", key):
        raise SystemExit("IndexNow: Schlüssel hat nicht die erwartete Form")
    ort = f"{BASIS}/{key}.txt"
    status, inhalt = hole(ort)
    if status != 200 or inhalt.strip() != key:
        raise SystemExit(f"IndexNow: Schlüsseldatei nicht online (HTTP {status}), nichts gemeldet")
    daten = json.dumps({"host": HOST, "key": key, "keyLocation": ort, "urlList": adressen}).encode("utf-8")
    anfrage = urllib.request.Request(ziel, data=daten, method="POST",
                                     headers={**KENNUNG, "Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as a:
            code = a.status
    except urllib.error.HTTPError as f:
        raise SystemExit(f"IndexNow: abgelehnt (HTTP {f.code})")
    except OSError as f:
        raise SystemExit(f"IndexNow: nicht erreichbar ({f})")
    print(f"IndexNow: {len(adressen)} Adresse(n) gemeldet (HTTP {code})")
    for a in adressen:
        print("  " + a)
    return len(adressen)


def main(argumente):
    if argumente[:1] == ["--ermitteln"] and len(argumente) >= 2:
        ergebnis = json.dumps(ermittle(argumente[1]))
        print(ergebnis)
        for a in argumente[2:]:
            if a.startswith("--ausgabe="):
                with open(a.split("=", 1)[1], "a", encoding="utf-8") as f:
                    f.write(f"meldung={ergebnis}\n")
    elif argumente == ["--senden"]:
        sende(json.loads(os.environ["MELDUNG"]))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
