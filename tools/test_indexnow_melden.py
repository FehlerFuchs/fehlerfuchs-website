"""Prüft indexnow_melden.py ohne Netz: py -3 tools/test_indexnow_melden.py"""

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import indexnow_melden as m

KEY = "0123456789abcdef0123456789abcdef"
B = m.BASIS


def karte(*pfade):
    return "".join(f"<loc>{B}{p}</loc>" for p in pfade)


class Ermitteln(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / f"{KEY}.txt").write_text(KEY, "utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def seite(self, pfad, inhalt):
        ordner = self.d / pfad.strip("/")
        ordner.mkdir(parents=True, exist_ok=True)
        (ordner / "index.html").write_text(inhalt, "utf-8")

    def lauf(self, online):
        return m.ermittle(self.d, hole=lambda a: online.get(a, (404, "")))["adressen"]

    def test_geaendert_neu_gleich_weg_und_noindex(self):
        for p, t in {"/": "Start", "/a/": "neu", "/b/": "frisch",
                     "/c/": '<meta name="robots" content="noindex">geheim'}.items():
            self.seite(p, t)
        (self.d / "sitemap.xml").write_text(karte("/", "/a/", "/b/", "/c/", "/werkstatt/"), "utf-8")
        online = {f"{B}/": (200, "Start"), f"{B}/a/": (200, "alt"), f"{B}/c/": (200, "x"),
                  f"{B}/sitemap.xml": (200, karte("/", "/a/", "/alt/"))}
        self.assertEqual(self.lauf(online), [f"{B}/a/", f"{B}/b/", f"{B}/alt/"])

    def test_gestaltung_und_erzeugt_zeile_zaehlen_nicht(self):
        self.seite("/", '<style>a{}</style><p class="x">Hallo</p> Zuletzt erzeugt: 02. Januar 2027')
        (self.d / "sitemap.xml").write_text(karte("/"), "utf-8")
        self.assertEqual(self.lauf({f"{B}/": (200, '<p class="y">Hallo</p> Zuletzt erzeugt: 01. Januar 2027')}), [])

    def test_stoerung_ist_keine_aenderung(self):
        self.seite("/", "Start")
        (self.d / "sitemap.xml").write_text(karte("/"), "utf-8")
        for status in (0, 500, 503):
            self.assertEqual(self.lauf({f"{B}/": (status, "")}), [])

    def test_ohne_schluesseldatei_abbruch(self):
        (self.d / f"{KEY}.txt").unlink()
        with self.assertRaises(SystemExit):
            self.lauf({})


class Senden(unittest.TestCase):
    def setUp(self):
        self.post = post = []
        self.antwort = antwort = {"code": 202}

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                post.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(antwort["code"])
                self.end_headers()

            def log_message(self, *a):
                pass

        self.s = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.ziel = f"http://127.0.0.1:{self.s.server_port}/"

    def tearDown(self):
        self.s.shutdown()
        self.s.server_close()

    def test_nur_oeffentliche_adressen(self):
        adressen = [f"{B}/a/", "https://example.org/", f"{B}/werkstatt/", f"{B}/a/?x=1", "http://fehlerfuchs.eu/"]
        n = m.sende({"key": KEY, "adressen": adressen}, hole=lambda a: (200, KEY), ziel=self.ziel)
        self.assertEqual(n, 1)
        self.assertEqual(self.post, [{"host": "fehlerfuchs.eu", "key": KEY,
                                      "keyLocation": f"{B}/{KEY}.txt", "urlList": [f"{B}/a/"]}])

    def test_nichts_geaendert_nichts_gesendet(self):
        self.assertEqual(m.sende({"key": KEY, "adressen": []}, ziel=self.ziel), 0)
        self.assertEqual(self.post, [])

    def test_schluesseldatei_fehlt_online(self):
        with self.assertRaises(SystemExit):
            m.sende({"key": KEY, "adressen": [f"{B}/a/"]}, hole=lambda a: (404, ""), ziel=self.ziel)
        self.assertEqual(self.post, [])

    def test_ablehnung_wird_gemeldet(self):
        self.antwort["code"] = 403
        with self.assertRaises(SystemExit):
            m.sende({"key": KEY, "adressen": [f"{B}/a/"]}, hole=lambda a: (200, KEY), ziel=self.ziel)


if __name__ == "__main__":
    unittest.main()
