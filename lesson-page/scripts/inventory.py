#!/usr/bin/env python3
"""List every topic in a codebase (and in reference pages) so none can be skipped silently.

    inventory.py <workdir>

Reads page.json -> "inventory": {"root": "...", "include": ["dir or file"], "exclude": ["glob"],
"reference": ["earlier page.html or notes.md"]}. Writes <workdir>/inventory.json.
validate.py calls collect() again itself, so editing inventory.json changes nothing.
"""
import ast
import fnmatch
import html
import json
import re
import sys
from pathlib import Path

SKIP_DIRS = {"node_modules", "__pycache__", "venv", "dist", "build", "target", "chroma_db", "vendor"}
CODE = {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".rb", ".c", ".h", ".cpp", ".cs", ".kt", ".swift", ".sh", ".sql"}
TEXT = CODE | {".html", ".htm", ".css", ".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".ini", ".cfg"}
GENERIC = re.compile(r"^[ \t]*(?:export\s+)?(?:default\s+)?(?:public\s+|private\s+|protected\s+|static\s+|async\s+|pub\s+)*"
                     r"(?:function\*?|func|fn|def|class|interface|struct|enum|trait|type)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)", re.M)
ARROW = re.compile(r"^[ \t]*(?:export\s+)?const\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?(?:\([^)\n]*\)|[A-Za-z_]\w*)\s*=>", re.M)


def wanted(path, root, exclude):
    """True for a readable project file. Secrets, hidden files, lock files and build output are left out."""
    rel = path.relative_to(root)
    if any(p.startswith(".") and p != ".env.example" or p in SKIP_DIRS for p in rel.parts):
        return False
    if any(fnmatch.fnmatch(str(rel), g) for g in exclude) or "lock" in path.name.lower():
        return False
    return path.suffix.lower() in TEXT or path.name in ("Dockerfile", "Makefile", ".env.example")


def python_items(text):
    """Functions, classes, methods, constants, environment variables, routes and error messages."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield ("class" if isinstance(node, ast.ClassDef) else "function"), node.name
            for deco in node.decorator_list:
                if (isinstance(deco, ast.Call) and getattr(deco.func, "attr", "") in ("get", "post", "put", "delete", "patch", "route", "api")
                        and deco.args and isinstance(deco.args[0], ast.Constant)):
                    yield "route", str(deco.args[0].value)
        elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args:
            first = node.exc.args[0]
            first = first.values[0] if isinstance(first, ast.JoinedStr) else first
            if isinstance(first, ast.Constant) and len(str(first.value).strip()) >= 8:
                yield "error", str(first.value).strip()
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in getattr(node, "targets", [getattr(node, "target", None)]):
                if isinstance(target, ast.Name) and target.id.isupper():
                    yield "constant", target.id


def file_items(path, text):
    """Every (kind, name) found in one file."""
    suffix = path.suffix.lower()
    for name in re.findall(r"""(?:getenv\(|environ\.get\(|environ\[|process\.env\.)\s*['"]?([A-Z][A-Z0-9_]{2,})""", text):
        yield "setting", name
    if path.name == ".env.example":
        for name in re.findall(r"^#?\s*([A-Z][A-Z0-9_]{2,})=", text, re.M):
            yield "setting", name
    if suffix == ".py":
        try:
            yield from python_items(text)
        except SyntaxError:
            for name in GENERIC.findall(text):
                yield "function", name
    elif suffix in CODE:
        for name in GENERIC.findall(text) + ARROW.findall(text):
            yield "function", name
    elif suffix in (".md",):
        for title in re.findall(r"^#{1,4}\s+(.+?)\s*#*$", re.sub(r"```.*?```", "", text, flags=re.S), re.M):
            yield "heading", title
    elif suffix in (".html", ".htm"):
        for tag, inner in re.findall(r"<(h[1-4]|button|summary|label)\b[^>]*>(.*?)</\1>", text, re.S):
            label = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", inner)).split())
            if len(label) > 1:
                yield ("heading" if tag[0] == "h" else "control"), label
    if path.name.startswith("requirements") and suffix == ".txt":
        for name in re.findall(r"^([A-Za-z][\w.-]+)", text, re.M):
            yield "dependency", name


def collect(work, meta):
    """Return (items, files). An item is {id, kind, name, file}; ids are stable between runs."""
    conf = meta["inventory"]
    base = (work / meta.get("source_root", ".")).resolve()
    root = (base / conf.get("root", ".")).resolve()
    paths = []
    for entry in conf.get("include", ["."]):
        target = root / entry
        if not target.exists():
            sys.exit(f"inventory include not found: {target}")
        paths += [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file())
    files = [p for p in dict.fromkeys(paths) if wanted(p, root, conf.get("exclude", [])) and work not in p.parents]
    items = {}
    references = [(base / r).resolve() for r in conf.get("reference", [])]
    for path, origin in [(p, "code") for p in files] + [(p, "reference") for p in references]:
        rel = path.name if origin == "reference" else str(path.relative_to(root))
        if origin == "code":
            items[f"file:{rel}"] = {"id": f"file:{rel}", "kind": "file", "name": path.name, "file": rel}
        for kind, name in file_items(path, path.read_text(errors="replace")):
            key = f"{'ref-' if origin == 'reference' else ''}{kind}:{rel}:{name}"
            items[key] = {"id": key, "kind": kind, "name": name, "file": rel}
    return list(items.values()), files


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: inventory.py <workdir>")
    work = Path(sys.argv[1]).resolve()
    items, files = collect(work, json.loads((work / "page.json").read_text()))
    (work / "inventory.json").write_text(json.dumps(items, indent=1))
    kinds = {}
    for item in items:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    print(f"{len(files)} files, {len(items)} items:", ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())))


if __name__ == "__main__":
    main()
