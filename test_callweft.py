"""Synthetic-only tests. Run with python -I -B -S test_callweft.py."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TOOL = HERE / "callweft.py"
SPEC = importlib.util.spec_from_file_location("callweft", TOOL)
cw = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = cw
SPEC.loader.exec_module(cw)


class Cases(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def put(self, name, text):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf8")
        return file

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", "-B", "-S", str(TOOL), *args],
                              cwd=self.root, capture_output=True, encoding="utf8",
                              timeout=15, check=False)

    def find(self, query, limit=8):
        return cw.search(str(self.root), query, limit)

    def test_demo_end_to_end(self):
        result = self.run_cli(str(HERE / "examples/shop"),
                              "Двойная отправка заказа при нажатии кнопки", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["indexed"], 6)
        self.assertEqual([r["symbol"] for r in data["results"]],
                         ["submit_order", "on_click", "test_twice"])
        self.assertEqual(data["results"][1]["relation"]["import_line"], 1)

    def test_english_and_camel_case(self):
        result = self.run_cli(str(HERE / "examples/shop"), "cart total")
        self.assertEqual(result.returncode, 0)
        self.assertIn("web/cart.ts:1  cartTotal", result.stdout)
        self.assertIn("line 1 imports web/cart.ts", result.stdout)

    def test_empty_and_invalid(self):
        self.assertEqual(self.run_cli(".", "something").returncode, 1)
        for args in [(".", " "), (".", "x", "--limit", "0"), (".", "x", "--limit", "51"),
                     ("missing", "x"), ("..", "x"), ("//remote/share", "x")]:
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(str(self.root), result.stderr)

    def test_no_root_or_query_in_errors(self):
        p = self.run_cli(".", "--unknown-example")
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("unknown-example", p.stderr)

    def test_static_only(self):
        self.put("module.py", 'raise RuntimeError("never run")\n'
                 'def find_me(): return "synthetic payload"\n')
        result = self.run_cli(".", "find_me", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("find_me", result.stdout)
        for text in ("never run", "synthetic payload", str(self.root), "return"):
            self.assertNotIn(text, result.stdout)

    def test_ignore_non_sources(self):
        for name in (".cache/t.py", "node_modules/t.ts", "private/t.py", "secret.py",
                     "app.config.ts", "settings.py", "test.py.bak", "assets.json", "app.min.js"):
            self.put(name, "def match_me(): pass")
        self.assertEqual(self.find("match_me")["indexed"], 0)

    def test_soft_links(self):
        src = self.put(".hidden/name.py", "def found(): pass")
        try:
            (self.root / "link.py").symlink_to(src)
            (self.root / "other").symlink_to(src.parent, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.find("found")["indexed"], 0)
        with self.assertRaises(ValueError):
            cw.search(str(self.root / "other"), "found")

    def test_hard_links(self):
        src = self.put(".hidden/example.py", "def found(): pass")
        try:
            os.link(src, self.root / "copy.py")
        except OSError:
            self.skipTest("hard links unavailable")
        self.assertEqual(self.find("found")["indexed"], 0)

    def test_skips_bad_inputs(self):
        self.put("broken.py", "def (")
        self.put("huge.py", " " * (cw.MAX_FILE + 1))
        self.put("data.py", "print()\0")
        (self.root / "bad.py").write_bytes(b"\xff")
        self.put("okay.py", "def lookup(): pass")
        result = self.find("lookup")
        self.assertEqual((result["indexed"], result["skipped"]), (1, 4))

    def test_missing_import_and_package_name_are_not_local(self):
        self.put("src/a.py", "import colors\n")
        self.put("src/other/colors.py", "def ocean(): pass")
        self.put("client.ts", "import { ocean } from 'colors'")
        self.put("colors.ts", "export function ocean() {}")
        rows = self.find("ocean")["results"]
        self.assertEqual(len(rows), 2)
        self.assertFalse(any("relation" in row for row in rows))

    def test_changed_and_removed(self):
        self.put("lib/data.ts", "export function getValue() {}")
        self.put("ui/card.ts", "import { getValue } from '../lib/data'")
        self.assertEqual(len(self.find("getValue")["results"]), 2)
        file = self.put("lib/data.ts", "\nexport function getItem() {}")
        self.assertEqual(self.find("getValue")["results"], [])
        self.assertEqual(self.find("getItem")["results"][0]["line"], 2)
        file.unlink()
        self.assertEqual(self.find("getItem")["results"], [])

    def test_parent_import(self):
        self.put("src/shop/store.py", "class RateLimit: pass")
        self.put("src/shop/views/show.py", "from ..store import RateLimit")
        rows = self.find("RateLimit")["results"]
        self.assertEqual(rows[1]["relation"]["kind"], "imports")

    def test_compound_names_and_uppercase_suffix(self):
        self.put("report.TS", "export function drawReport() {}")
        self.put("layout.py", "def draw_card(): pass")
        self.assertEqual(self.find("draw_box")["results"], [])
        self.assertEqual(self.find("drawBox")["results"], [])
        self.assertEqual(len(self.find("draw")["results"]), 2)
        self.assertEqual(self.find("drawReport")["results"][0]["path"], "report.TS")

    def test_skips_unrelated_files_and_orders_ties(self):
        for name in ("z.py", "a.py", "c.py"):
            self.put(name, "def show_menu(): pass")
        self.put("unrelated.py", "def shop(): pass")
        self.assertEqual([r["path"] for r in self.find("show_menu", 2)["results"]],
                         ["a.py", "c.py"])
        self.assertEqual(self.find("absent")["results"], [])

    def test_cyrillic_and_spaces(self):
        self.put("Мой проект/витрина.py", "async def корзина(): pass")
        self.assertEqual(self.find("корзина")["results"][0]["path"], "Мой проект/витрина.py")

    def test_file_and_byte_limits(self):
        for i in range(3):
            self.put(f"m{i}.py", "def show(): pass")
        with patch.object(cw, "MAX_FILES", 1):
            result = self.find("show")
            self.assertTrue(result["partial"])
            self.assertEqual(result["indexed"], 1)
        with patch.object(cw, "MAX_TOTAL", 8):
            result = self.find("show")
            self.assertTrue(result["partial"])
            self.assertEqual(result["indexed"], 0)

    def test_bounded_scan(self):
        for i in range(6):
            self.put(f"p/{i}.py", "class Node: pass")
        with patch.object(cw, "MAX_ENTRIES", 3):
            result = self.find("Node")
            self.assertTrue(result["partial"])
            self.assertLessEqual(result["indexed"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
