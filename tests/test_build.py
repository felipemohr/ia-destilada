"""Testes do gerador. Usam só tests/fixtures e pastas temporárias."""
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"


class Build(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.src, self.content, self.out = (self.base / n for n in ("origem", "content", "dist"))
        self.src.mkdir()
        (self.content / "editions").mkdir(parents=True)
        self.sample = json.loads((FIX / "2026-01-05.json").read_text(encoding="utf-8"))

    def save(self, data, name):
        (self.src / name).write_text(json.dumps(data), encoding="utf-8")

    def day(self, date, **changes):
        data = json.loads(json.dumps(self.sample))
        data.update(id=date, window_start=f"{date}T00:00:00-03:00", window_end=f"{date}T23:00:00-03:00", **changes)
        self.save(data, f"{date}.json")

    def run_build(self, ok=True, imported=True):
        args = ["--content", self.content, "--out", self.out]
        if imported:
            args += ["--import", self.src]
        p = subprocess.run([sys.executable, ROOT / "build.py", *args], capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        return p.stderr

    def index(self):
        return json.loads((self.out / "data/index.json").read_text(encoding="utf-8"))

    def month(self, key):
        return json.loads((self.out / self.index()["months"][key]).read_text(encoding="utf-8"))

    def test_only_public_fields_and_safe_urls(self):
        self.day("2026-01-05")
        self.assertIn("URL descartada", self.run_build())
        for path in [*self.content.rglob("*.json"), *self.out.rglob("*.json")]:
            body = path.read_text(encoding="utf-8")
            for bad in ("campo_interno", "rascunho", "javascript:"):
                self.assertNotIn(bad, body)
        item = self.month("2026-01")[0]["items"][0]
        self.assertEqual(item["title"], self.sample["items"][0]["title"])  # texto intacto
        self.assertEqual(item["sources"][1], {"label": "Fonte ruim", "url": ""})
        self.assertNotIn("alert(1)", (self.out / "index.html").read_text(encoding="utf-8"))

    def test_internal_note_stays_in_archive_only(self):
        self.day("2026-01-05", note="Nota interna de teste")
        self.day("2026-01-06", note="Nota interna de teste", items=[], reading_minutes=0)
        self.run_build()
        for date in ("2026-01-05", "2026-01-06"):
            saved = json.loads((self.content / f"editions/{date}.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["note"], "Nota interna de teste")
        self.assertTrue(all("note" not in ed for ed in self.month("2026-01")))
        for path in self.out.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"Nota interna de teste", path.read_bytes(), path)
        app = (self.out / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("ed.note", app)
        self.assertIn("Nenhuma notícia nesta edição.", app)  # aviso simples da edição vazia

    def test_unsafe_urls(self):
        sys.path.insert(0, str(ROOT))
        from build import safe_url
        for url in ("javascript:alert(1)", "data:text/html,x", "//example.org", "https://a:b@example.org",
                    "ftp://example.org", "https://exa mple.org", "https://", "http://[x"):
            self.assertFalse(safe_url(url), url)
        self.assertTrue(safe_url("http://example.org/x?a=1&b=2"))

    def test_app_js_never_uses_html_injection(self):
        code = (ROOT / "src/app.js").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", code))

    def test_requests_have_a_deadline(self):
        # Sem prazo, um pedido sem resposta deixava a tela vazia para sempre.
        js = (ROOT / "src/app.js").read_text(encoding="utf-8")
        self.assertEqual(js.count("fetch("), 1)  # todo download passa por getText
        self.assertIn("signal: limiter.signal", js)
        self.assertIn("limiter.abort()", js)

    def test_history_is_split_by_month(self):
        for date in ("2025-12-31", "2026-01-01", "2026-01-02"):
            self.day(date)
        self.run_build()
        index = self.index()
        self.assertEqual([d["d"] for d in index["days"]], ["2025-12-31", "2026-01-01", "2026-01-02"])
        self.assertEqual(sorted(index["months"]), ["2025-12", "2026-01"])
        december = index["months"]["2025-12"]
        self.day("2026-01-03")
        self.run_build()
        self.assertEqual(self.index()["months"]["2025-12"], december)  # mês antigo não muda

    def test_item_link_survives_reorder_and_title_fix(self):
        first = self.sample["items"][0]
        second = dict(first, title="Outra", sources=[{"label": "B", "url": "https://example.org/b"}])
        self.day("2026-01-05", items=[first, second])
        self.run_build()
        before = [i["k"] for i in self.month("2026-01")[0]["items"]]
        self.assertEqual(len(set(before)), 2)
        self.day("2026-01-05", items=[second, dict(first, title="Título corrigido")])
        self.run_build()
        self.assertEqual([i["k"] for i in self.month("2026-01")[0]["items"]], before[::-1])

    def test_weekly(self):
        self.day("2026-01-05")
        shutil.copy(FIX / "semanal-exemplo.json", self.src / "resumo.json")
        self.run_build()
        self.assertEqual(list(self.index()["weeks"]), ["2026-01-04"])
        self.assertTrue((self.content / "weekly/2026-01-04.json").is_file())
        bad = json.loads((FIX / "semanal-exemplo.json").read_text(encoding="utf-8"))
        bad["week_start"] = "2026-01-05"
        self.save(bad, "resumo.json")
        self.assertIn("domingo", self.run_build(ok=False))
        for day, ok in (("2026-01-10", True), ("2026-01-11", False)):      # sábado fecha a semana
            week = json.loads((FIX / "semanal-exemplo.json").read_text(encoding="utf-8"))
            week["highlights"][0]["days"] = [day]
            self.save(week, "resumo.json")
            self.run_build(ok=ok)

    def test_no_weekly_no_editions(self):
        self.run_build()
        self.assertEqual(self.index()["weeks"], {})
        self.assertEqual(self.index()["days"], [])

    def test_bad_input_keeps_site_and_content(self):
        self.day("2026-01-05")
        self.run_build()
        before = (self.out / "data/index.json").read_bytes()
        self.day("2026-01-06")
        self.day("2026-01-07", reading_minutes="dois")
        self.run_build(ok=False)
        self.assertEqual((self.out / "data/index.json").read_bytes(), before)
        self.assertFalse((self.content / "editions/2026-01-06.json").exists())

    def test_import_never_deletes_and_skips_non_daily(self):
        self.day("2026-01-05")
        self.run_build()
        (self.src / "2026-01-05.json").unlink()
        self.save(dict(self.sample, id="2026-01-05-especial"), "x.json")
        self.assertIn("ignorado", self.run_build())
        self.assertEqual(len(self.index()["days"]), 1)

    def test_refuses_to_replace_foreign_folder(self):
        self.out.mkdir()
        (self.out / "importante.txt").write_text("x")
        self.run_build(ok=False)
        self.assertTrue((self.out / "importante.txt").exists())

    def test_shell_works_in_a_subfolder(self):
        self.day("2026-01-05")
        self.run_build()
        html = (self.out / "index.html").read_text(encoding="utf-8")
        local = set(re.findall(r'(?:href|src)="([^"]*)"', html))
        css = (self.out / "app.css").read_text(encoding="utf-8")
        for url in local | set(re.findall(r"url\(([^)]*)\)", css)):
            self.assertFalse(url.startswith(("/", "http")), url)
            if not url.startswith("#"):
                self.assertTrue((self.out / url).is_file(), url)
                self.assertIn(f'"{url}"', (self.out / "sw.js").read_text(encoding="utf-8"))  # também sem conexão
        manifest = json.loads((self.out / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual((manifest["start_url"], manifest["scope"]), ("./", "./"))
        for icon in manifest["icons"]:
            data = (self.out / icon["src"]).read_bytes()
            self.assertEqual("%dx%d" % struct.unpack(">II", data[16:24]), icon["sizes"])
        worker = (self.out / "sw.js").read_text(encoding="utf-8")
        self.assertNotRegex(worker, r"__[A-Z]+__")

    def test_share_preview_image(self):
        self.day("2026-01-05")
        self.run_build()
        html = (self.out / "index.html").read_text(encoding="utf-8")
        tags = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[^"]+)" content="([^"]*)">', html))
        self.assertTrue(tags["og:image"].startswith(tags["og:url"]))
        self.assertEqual(tags["og:image"], tags["twitter:image"])
        image = (self.out / tags["og:image"].removeprefix(tags["og:url"])).read_bytes()
        self.assertLess(len(image), 300_000)  # arquivos grandes podem ficar sem preview em alguns aplicativos
        frame = image.index(b"\xff\xc0")
        height, width = struct.unpack(">HH", image[frame + 5:frame + 9])
        self.assertEqual((str(width), str(height)), (tags["og:image:width"], tags["og:image:height"]))

    def test_public_project_has_no_private_traces(self):
        for path in ROOT.rglob("*"):
            parts = path.relative_to(ROOT).parts
            if path.is_file() and not {"dist", "__pycache__", ".git"} & set(parts) and path.suffix not in (".png", ".webp", ".jpg"):
                body = path.read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"/(?:var/lib|home|Users)/\w|[\w.]+@(?:gmail|outlook|hotmail)\.", body), path)


if __name__ == "__main__":
    unittest.main()
