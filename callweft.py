"""Callweft: find declarations and follow local imports without running a project."""

from __future__ import annotations

import argparse
import ast
from collections import deque
from dataclasses import dataclass, field
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import warnings

VERSION = "0.1.0"
EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs"}
EXCLUDED = {
    "venv", "env", "site-packages", "node_modules", "vendor", "build", "dist",
    "target", "coverage", "__pycache__", "out", "generated", "migrations",
}
PRIVATE = re.compile(
    r"(?:^|[._ -])(?:secrets?|credentials?|private|tokens?|passwords?|keys?|"
    r"config|settings|local|cookies?|sessions?|personal|backups?)(?:[._ -]|$)", re.I
)
MAX_FILE, MAX_TOTAL = 256_000, 16 * 1024 * 1024
MAX_FILES, MAX_ENTRIES, MAX_DEPTH = 640, 20_000, 14
MAX_SYMBOLS, MAX_IMPORTS = 200, 200
# Short stems map common Russian issue descriptions to code vocabulary.
ALIASES = {
    "заказ": "order", "оплат": "payment checkout pay", "платеж": "payment",
    "кноп": "button click", "нажат": "click", "повтор": "retry duplicate twice",
    "двойн": "double duplicate twice", "дубл": "duplicate", "отправ": "submit send",
    "поиск": "search find", "ошиб": "error", "вход": "login auth",
    "пользовател": "user", "изображ": "image", "фото": "photo image",
    "товар": "product item", "сохран": "save store", "удал": "delete remove",
    "корзин": "cart", "файл": "file", "загруз": "upload load", "проверк": "check",
    "письм": "email mail", "скидк": "discount", "возврат": "refund",
}
STOP = set("the for that with and from please where findme this fix при как где это для найти исправь".split())
CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def terms(text: str) -> set[str]:
    words = re.findall(r"[^\W_]+", CAMEL.sub(" ", text).casefold().replace("ё", "е"))
    return {w for w in words if len(w) > 1 and w not in STOP}


def query_terms(text: str) -> set[str]:
    words = terms(text)
    extra = {word for stem, variants in ALIASES.items()
             if any(w.startswith(stem) for w in words) for word in variants.split()}
    return words | extra


def linked(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def root_folder(raw: str) -> Path:
    if not raw or raw.startswith(("//", "\\")) or "://" in raw:
        raise ValueError
    path = Path(raw)
    if ".." in path.parts or (path.drive and not path.is_absolute()):
        raise ValueError
    root = path.absolute()
    if os.name == "nt":
        import ctypes
        if (len(root.drive) != 2 or not root.drive[0].isalpha()
                or ctypes.windll.kernel32.GetDriveTypeW(root.anchor) not in (2, 3, 6)):
            raise ValueError
        reserved = getattr(os.path, "isreserved", lambda p: Path(p).is_reserved())
        if any(reserved(p) or ":" in p or p.endswith((" ", ".")) for p in root.parts[1:]):
            raise ValueError
    if not root.name or root == Path.home() or root.name.casefold() in EXCLUDED:
        raise ValueError
    if root.name.startswith(".") or PRIVATE.search(root.name):
        raise ValueError
    for component in [*reversed(root.parents), root]:
        info = component.lstat()
        if linked(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError
    return root


def visible(name: str) -> bool:
    return (not name.startswith(".") and name.casefold() not in EXCLUDED
            and not PRIVATE.search(name) and len(name) <= 120
            and all(c.isalnum() or c in "._- " for c in name))


@dataclass
class Coverage:
    indexed: int = 0
    skipped: int = 0
    partial: bool = False
    bytes_read: int = 0


def sources(root: Path, stats: Coverage):
    """Breadth first, bounded, local regular files only. Never follow links."""
    queue = deque([(root, 0)])
    remaining = MAX_ENTRIES
    while queue:
        folder, depth = queue.popleft()
        try:
            if linked(folder.lstat()) or not folder.resolve(strict=True).is_relative_to(root):
                stats.skipped += 1
                continue
            names = []
            with os.scandir(folder) as entries:
                for entry in entries:
                    if remaining == 0:
                        stats.partial = True
                        break
                    remaining -= 1
                    if visible(entry.name):
                        names.append(entry.name)
        except OSError:
            if folder == root:
                raise
            stats.skipped += 1
            continue
        for name in sorted(names):
            path = folder / name
            try:
                info = path.lstat()
                if linked(info):
                    stats.skipped += 1
                    continue
                if stat.S_ISDIR(info.st_mode):
                    if depth < MAX_DEPTH:
                        queue.append((path, depth + 1))
                    else:
                        stats.partial = True
                    continue
                if path.suffix.lower() not in EXTENSIONS or name.lower().endswith((".d.ts", ".min.js")):
                    continue
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or info.st_size > MAX_FILE
                        or not path.resolve(strict=True).is_relative_to(root)):
                    stats.skipped += 1
                    continue
                if stats.indexed >= MAX_FILES or stats.bytes_read + info.st_size > MAX_TOTAL:
                    stats.partial = True
                    return
                with path.open("rb") as stream:
                    actual = os.fstat(stream.fileno())
                    if (not os.path.samestat(info, actual) or actual.st_nlink != 1
                            or not stat.S_ISREG(actual.st_mode)):
                        stats.skipped += 1
                        continue
                    data = stream.read(info.st_size + 1)
                stats.bytes_read += len(data)
                if len(data) != info.st_size or b"\0" in data:
                    stats.skipped += 1
                    continue
                yield path.relative_to(root).as_posix(), data.decode("utf-8-sig")
            except (OSError, UnicodeError, ValueError):
                stats.skipped += 1
        if not remaining and queue:
            stats.partial = True
            return


@dataclass
class Outline:
    symbols: list[tuple[str, int]] = field(default_factory=list)
    imports: list[tuple[str, int]] = field(default_factory=list)
    partial: bool = False

    def add(self, symbol: str, line: int):
        if len(self.symbols) >= MAX_SYMBOLS:
            self.partial = True
        elif symbol.isidentifier() and len(symbol) <= 100:
            self.symbols.append((symbol, line))

    def link(self, ref: str, line: int):
        if len(self.imports) >= MAX_IMPORTS:
            self.partial = True
        elif ref and len(ref) <= 240:
            self.imports.append((ref, line))


def python_outline(source: str) -> Outline:
    result = Outline()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            result.add(node.name, node.lineno)
        elif isinstance(node, ast.Import):
            for item in node.names:
                result.link(item.name, node.lineno)
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            if node.module:
                result.link(base, node.lineno)
            for item in node.names:
                result.link(base + ("." if node.module else "") + item.name, node.lineno)
    return result


JS_DECL = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?"
    r"(?:function|class|interface|enum|type|const|let|var)\s+([A-Za-z_]\w*)"
)
JS_IMPORT = re.compile(
    r"""^\s*(?:import|export)\s+(?:[^'"]{1,512}\bfrom\s*)?['"](\.{1,2}/[^'"]+)['"]"""
)


def script_outline(source: str) -> Outline:
    """Conservative single-line ESM patterns, no compiler or package lookup."""
    result = Outline()
    for line, raw in enumerate(source.splitlines(), 1):
        if len(raw) > 2048:
            result.partial = True
            continue
        if match := JS_DECL.match(raw):
            result.add(match[1], line)
        if match := JS_IMPORT.match(raw):
            result.link(match[1], line)
    return result


def resolve_import(name: str, ref: str, paths: set[str]) -> str | None:
    """Resolve inside the existing index. An import never triggers disk I/O."""
    parent = PurePosixPath(name).parent
    if name.lower().endswith(".py"):
        level = len(ref) - len(ref.lstrip("."))
        target = ref[level:].replace(".", "/")
        if level:
            if level - 1 > len(parent.parts):
                return None
            for _ in range(level - 1):
                parent = parent.parent
            bases = [(parent / target).as_posix()]
        else:
            bases = [target, "src/" + target]
        options = [base + ext for base in bases for ext in (".py", "/__init__.py")]
    else:
        if not ref.startswith(("./", "../")):
            return None
        parts = list(parent.parts)
        for part in PurePosixPath(ref).parts:
            if part == "..":
                if not parts:
                    return None
                parts.pop()
            else:
                parts.append(part)
        stem = "/".join(parts)
        options = [stem]
        for ext in (".js", ".ts", ".jsx", ".tsx", ".mjs"):
            options.extend((stem + ext, stem + "/index" + ext))
    return next((path for path in options if path in paths and path != name), None)


def rank(index: dict[str, Outline], query: str, limit: int) -> list[dict]:
    wanted = query_terms(query)
    exact = query.strip().casefold()
    # Code-shaped queries should not survive a rename just because one word matches.
    strict = query.strip().isidentifier() and ("_" in exact or CAMEL.search(query.strip()))
    edges = {name: {} for name in index}
    paths = set(index)
    candidates = {}
    for path, item in index.items():
        for ref, line in item.imports:
            target = resolve_import(path, ref, paths)
            if target:
                edges[path].setdefault(target, ("imports", line))
                edges[target].setdefault(path, ("imported_by", line))
        # One direct result per file, with a stable preference for earlier lines.
        best, hit = 0, None
        for symbol, line in item.symbols:
            score = 0 if strict else 10 * len(terms(symbol) & wanted)
            score += 100 * (symbol.casefold() == exact)
            if score > best:
                best, hit = score, (symbol, line)
        filename = PurePosixPath(path)
        file_score = 0 if strict else 4 * len(terms(filename.stem) & wanted)
        if strict and filename.stem.casefold() == exact:
            file_score += 30
        if exact in (path.casefold(), filename.name.casefold()):
            file_score += 120
        if best or file_score:
            candidates[path] = (best + file_score, hit)

    results = []
    for path in index:
        score, hit = candidates.get(path, (0, None))
        links = sorted((other for other in edges[path] if other in candidates),
                       key=lambda p: (-candidates[p][0], p))
        if not score and not links:
            continue
        row = {"path": path}
        if hit:
            row.update(symbol=hit[0], line=hit[1])
        if links:
            other = links[0]
            kind, line = edges[path][other]
            row["relation"] = {"kind": kind, "path": other, "import_line": line}
        # Include one-hop neighbors, never fill the list with unrelated code.
        results.append((score, candidates[links[0]][0] if links else 0, row))
    results.sort(key=lambda entry: (-entry[0], -entry[1], entry[2]["path"]))
    return [row for _, _, row in results[:limit]]


def search(root: str, query: str, limit: int = 8) -> dict:
    if not 1 <= limit <= 50 or not query.strip() or len(query) > 400:
        raise ValueError
    stats = Coverage()
    index = {}
    for name, source in sources(root_folder(root), stats):
        try:
            item = python_outline(source) if name.lower().endswith(".py") else script_outline(source)
        except (ValueError, SyntaxError, RecursionError, OverflowError):
            stats.skipped += 1
            continue
        stats.partial |= item.partial
        stats.indexed += 1
        index[name] = item
    return {"indexed": stats.indexed, "skipped": stats.skipped, "partial": stats.partial,
            "results": rank(index, query, limit)}


def display(report: dict) -> str:
    heading = f"Indexed {report['indexed']} | skipped candidates {report['skipped']}"
    if report["partial"]:
        heading += " | limited coverage"
    lines = [heading]
    for row in report["results"]:
        line = row["path"]
        if "symbol" in row:
            line += f":{row['line']}  {row['symbol']}"
        if "relation" in row:
            edge = row["relation"]
            number = edge["import_line"]
            if edge["kind"] == "imports":
                line += f"  [line {number} imports {edge['path']}]"
            else:
                line += f"  [imported by {edge['path']}:{number}]"
        lines.append(line)
    if not report["results"]:
        lines.append("No match. Try a symbol, filename or shorter query.")
    return "\n".join(lines)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. Run callweft.py --help for usage.\n")


def main(argv=None) -> int:
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", help="explicit root of a trusted, stable local source tree")
    parser.add_argument("query", help="English or Russian words, symbol or filename")
    parser.add_argument("--limit", type=int, default=8, help="1 to 50 files (default 8)")
    parser.add_argument("--json", action="store_true", help="emit a structured report")
    parser.add_argument("--version", action="version", version=f"Callweft {VERSION}")
    args = parser.parse_args(argv)
    try:
        report = search(args.folder, args.query, args.limit)
    except (OSError, ValueError, RuntimeError):
        print("Check the local folder, query (1-400 characters) and limit (1-50).",
              file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else display(report))
    return 0 if report["results"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
