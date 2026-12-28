"""Runs a project's real entry point, records every call, and writes the step-through page.

Usage (from the project folder, with the project's own Python):
    python build.py SCENARIO.py

SCENARIO.py defines CONFIG (a dict) and, for programs that wait for input such as servers, drive().
It may also define describe(value), which turns an object of the project into text for the data panel.
Every caller line on the page comes from the recorded run. Nothing is filled in by hand.
"""
import ast
import json
import os
import re
import runpy
import sys
import tempfile
import threading
import traceback
from pathlib import Path

SCENARIO = Path(sys.argv[1]).resolve()
ROOT = Path.cwd().resolve()
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template.html"
SKIP = ("/.venv/", "/venv/", "/site-packages/", "/.archify/", "/node_modules/")
PALETTE = ["#1565c0", "#6a1b9a", "#6d4c41", "#00838f", "#2e7d32", "#558b2f", "#827717", "#a0522d",
           "#ad1457", "#4e342e", "#283593", "#ef6c00", "#455a64"]
STAGE_COLOURS = ["#3949ab", "#00796b", "#0d63d6", "#1b7f3b", "#7b1fe0", "#c2185b", "#d84315"]
MARK = re.compile(r"^\s*# (\([0-9]+\)|[\u2460-\u2473\u3251-\u325f\u32b1-\u32bf]) (.*)$")

# Outside services watched without being asked. A scenario can add to these or replace one by name.
# "outer_only" means: skip the call when another watched service already made it.
KNOWN_SERVICES = [
    {"name": "Language model", "short": "LLM", "sub": "outside your code", "colour": "#c2185b",
     "path": "langchain_core/language_models/", "functions": ["invoke", "stream", "ainvoke", "astream"],
     "returns": ["invoke", "stream", "ainvoke", "astream"]},
    {"name": "Model API", "short": "API", "sub": "OpenAI, Anthropic or Groq", "colour": "#880e4f",
     "path": "/resources/", "packages": ["openai", "anthropic", "groq"], "functions": ["create"], "returns": ["create"],
     "outer_only": True},
    {"name": "Chroma database", "short": "DB", "sub": "vector store", "colour": "#00695c",
     "path": "langchain_chroma/", "functions": ["add_texts", "add_documents", "get", "delete", "similarity_search",
                                               "similarity_search_with_score"],
     "returns": ["get", "similarity_search", "similarity_search_with_score"]},
    {"name": "Chroma database", "short": "DB", "sub": "vector store", "colour": "#00695c",
     "path": "chromadb/api/models/", "functions": ["add", "upsert", "query", "get", "delete"],
     "returns": ["query", "get"], "outer_only": True},
    {"name": "Reranker model", "short": "RR", "sub": "scores passages", "colour": "#5d4037",
     "path": "sentence_transformers/cross_encoder/", "functions": ["predict"], "returns": ["predict"]},
    {"name": "Embedding model", "short": "EMB", "sub": "text to numbers", "colour": "#4527a0",
     "path": "sentence_transformers/", "functions": ["encode", "encode_query", "encode_document"],
     "returns": ["encode", "encode_query", "encode_document"]},
    {"name": "Web API", "short": "WEB", "sub": "HTTP request", "colour": "#37474f",
     "path": "httpx/_client.py", "functions": ["send"], "returns": ["send"], "outer_only": True},
    {"name": "Web API", "short": "WEB", "sub": "HTTP request", "colour": "#37474f",
     "path": "requests/sessions.py", "functions": ["request"], "returns": ["request"], "outer_only": True},
]

SECRET_NAME = re.compile(r"(?i)(api[_-]?key|secret|token$|_token|passw(or)?d|passwd|private[_-]?key|credential|authorization|cookie)")
SECRET_SHAPE = re.compile(r"sk-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}"
                          r"|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|hf_[A-Za-z0-9]{30,}"
                          r"|-----BEGIN [A-Z ]*PRIVATE KEY-----")
HIDDEN = "<hidden>"
CO_GENERATOR = 0x20 | 0x80 | 0x200  # generator, coroutine and async generator

# What the run showed. A function is keyed by (file, first line), so two with the same name stay apart.
calls, loaded, order, first_run, clock = {}, {}, [], {}, [0]
services, seen, live, unlisted = [], {}, {}, {}
options = {"values": False, "keep": 3, "describe": None}


def rel(code):
    """Project-relative path of a frame's file, or None for library code and the scenario."""
    p = code.co_filename
    if p.startswith("<"):
        return None
    # A script started by a relative path keeps ".." in its name, so tidy it before comparing.
    p = os.path.abspath(p)
    if not p.startswith(str(ROOT) + "/") or p == str(SCENARIO) or any(s in p for s in SKIP):
        return None
    return p[len(str(ROOT)) + 1:]


def cut(text, size):
    """Text no longer than size."""
    return text if len(text) <= size else text[:size] + "..."


def render(value, depth=0):
    """A short, safe text for one value. Objects are never asked to print themselves."""
    try:
        if value is None or type(value) in (bool, int, float):
            return repr(value)
        if type(value) is str:
            return repr(cut(value, 600))
        if type(value) is bytes:
            return f"<{len(value)} bytes>"
        if options["describe"] and (text := options["describe"](value)) is not None:
            return cut(str(text), 1500)
        if isinstance(value, Path):
            return str(value)
        if type(value) in (list, tuple, set, dict):
            if depth >= 3:
                return f"<{type(value).__name__} of {len(value)}>"
            if type(value) is dict:
                items = [f"{render(k, depth + 1)}: "
                         + (HIDDEN if type(k) is str and SECRET_NAME.search(k) and v else render(v, depth + 1))
                         for k, v in list(value.items())[:8]]
                left, right = "{", "}"
            else:
                items = [render(v, depth + 1) for v in list(value)[:8]]
                left, right = ("[", "]") if type(value) is list else ("(", ")")
            if len(value) > 8:
                items.append(f"... {len(value)} in all")
            return left + ", ".join(items) + right
        return f"<{type(value).__name__}>"
    except Exception:
        return f"<{type(value).__name__}, could not be shown>"


def start_record(frame):
    """A record of one call's arguments, taken as it starts."""
    code = frame.f_code
    count = code.co_argcount + code.co_kwonlyargcount + bool(code.co_flags & 4) + bool(code.co_flags & 8)
    args = []
    for name in code.co_varnames[:count]:
        if name in ("self", "cls") or name not in frame.f_locals:
            continue
        value = frame.f_locals[name]
        args.append([name, HIDDEN if SECRET_NAME.search(name) and value else render(value)])
    return {"args": args, "result": None, "pieces": 0, "parts": []}


def project_caller(frame):
    """The nearest project frame above this one, or None."""
    back = frame.f_back
    while back and not rel(back.f_code):
        back = back.f_back
    return back


def matches(service, code):
    """True when a library function is one this service watches."""
    if code.co_name not in service["functions"] or service["path"] not in code.co_filename:
        return False
    return not service.get("packages") or any(f"/{p}/" in code.co_filename for p in service["packages"])


def watch_library(frame):
    """Records a call from a project line into a watched service, and notes other libraries it calls."""
    code = frame.f_code
    for n, service in enumerate(services):
        if code.co_name not in service["functions"] or not matches(service, code):
            continue
        back, middle = frame.f_back, []
        while back and not rel(back.f_code):
            middle.append(back.f_code)
            back = back.f_back
        if not back:
            return
        if service.get("outer_only") and any(matches(other, c) for c in middle for other in services):
            return
        if service["name"] == "Web API":
            address = str(getattr(frame.f_locals.get("request"), "url", "")) + str(frame.f_locals.get("url", ""))
            if re.search(r"127\.0\.0\.1|localhost", address):
                return
        key = (n, rel(back.f_code), back.f_lineno)
        entry = seen.get(key)
        if not entry:
            clock[0] += 1
            library = code.co_filename.split("site-packages/")[-1]
            entry = seen[key] = {"when": clock[0], "name": code.co_name, "library": library,
                                 "line": code.co_firstlineno, "records": [], "returned": False}
        record = start_record(frame) if options["values"] and len(entry["records"]) < options["keep"] else None
        if record:
            entry["records"].append(record)
        live[id(frame)] = (frame, record, entry)
        return
    # Not a watched service: remember which other libraries project lines call directly.
    back = frame.f_back
    if back and "site-packages/" in code.co_filename and rel(back.f_code) and not code.co_name.startswith("<"):
        package = code.co_filename.split("site-packages/")[-1].split("/")[0].removesuffix(".py")
        unlisted.setdefault(package, set()).add(code.co_name)


def watch(frame, event, arg):
    """Records who called each project function, which line imported each file, and what went in and out."""
    if event == "return":
        held = live.get(id(frame))
        if not held or held[0] is not frame:
            return
        _, record, entry = held
        generator = frame.f_code.co_flags & CO_GENERATOR
        if entry is not None:
            entry["returned"] = True
        if record:
            if not generator:
                record["result"] = render(arg)
            elif arg is not None:
                record["pieces"] += 1
                record["result"] = render(arg)
                if len(record["parts"]) < 400:
                    record["parts"].append(record["result"])
        if not generator:
            del live[id(frame)]
        return
    if event != "call":
        return
    held = live.get(id(frame))
    if held and held[0] is frame:
        return  # A generator being resumed, not a new call.
    code = frame.f_code
    if not (f := rel(code)):
        watch_library(frame)
        return
    back = project_caller(frame)
    src = (rel(back.f_code), back.f_lineno, back.f_code.co_name) if back else None
    name = code.co_name
    if name == "<module>":
        if f not in loaded:
            loaded[f] = src
            order.append((f, None))
    elif not name.startswith("<"):
        key = (f, code.co_firstlineno)
        if key not in calls:
            clock[0] += 1
            first_run[key] = clock[0]
            calls[key] = {"callers": [], "records": []}
            order.append(key)
        entry = calls[key]
        if src and src not in entry["callers"]:
            entry["callers"].append(src)
        record = start_record(frame) if options["values"] and len(entry["records"]) < options["keep"] else None
        if record:
            entry["records"].append(record)
        if record or code.co_flags & CO_GENERATOR:
            live[id(frame)] = (frame, record, None)


def number(label):
    """The value of a circled or bracketed step label."""
    if label[0] == "(":
        return int(label[1:-1])
    c = ord(label)
    return c - 0x245F if c < 0x2500 else c - 0x3251 + 21 if c <= 0x325F else c - 0x32B1 + 36


def label_of(n):
    """The label for a step number."""
    if n <= 20:
        return chr(0x2460 + n - 1)
    if n <= 35:
        return chr(0x3251 + n - 21)
    return chr(0x32B1 + n - 36) if n <= 50 else f"({n})"


def lines_of(f):
    """The lines of one project file."""
    return (ROOT / f).read_text().split("\n")


def top_of(node):
    """Index of a definition's first line, counting decorators."""
    return min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1


def parse(f):
    """A file's lines, tree and definitions. A method's name includes its class."""
    lines = lines_of(f)
    tree = ast.parse("\n".join(lines))
    nodes = []

    def visit(parent, prefix):
        for child in ast.iter_child_nodes(parent):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                child.qual = prefix + child.name
                nodes.append(child)
                visit(child, child.qual + "." if isinstance(child, ast.ClassDef) else "")
            else:
                visit(child, prefix)

    visit(tree, "")
    return lines, tree, nodes


def ident(f, node):
    """The key the recorder used for a definition."""
    return (f, top_of(node) + 1)


def explain(node):
    """The first paragraph of a function's own docstring, or nothing."""
    text = ast.get_docstring(node) or ""
    return " ".join(text.split("\n\n")[0].split()).removeprefix("What: ")


def step(f, start, end, lines, **more):
    """One step, holding the code from start to end without trailing blank lines."""
    while end > start and not lines[end - 1].strip():
        end -= 1
    return {"file": f, "name": "", "from": None, "also": [], "why": "", "doc": "", "calls": [],
            "start": start + 1, "code": lines[start:end], **more}


def function_step(f, node, start, lines, **more):
    """The step for a function that ran, with who called it and what it was given."""
    key = ident(f, node)
    entry = calls[key]
    out = step(f, start, node.end_lineno, lines, name=node.qual, key=key, doc=explain(node), **more)
    out["calls"] = entry["records"]
    if entry["callers"]:
        out["from"] = entry["callers"][0][:2]
        out["also"] = [f"{a}:{b} in {c}()" for a, b, c in entry["callers"][1:]]
    else:
        out["why"] = "No line in this project calls it. A library does."
    return out


def from_comments(files, cfg):
    """Steps taken from numbered comments in the code, for the blocks that ran."""
    steps = []
    for f in files:
        lines, tree, nodes = parse(f)
        marks = [i for i, line in enumerate(lines) if MARK.match(line)]
        for i in marks:
            label, text = MARK.match(lines[i]).groups()
            j = i + 1
            while j < len(lines) and (not lines[j].strip() or lines[j].strip().startswith(("#", "@"))):
                j += 1
            node = next((n for n in nodes if n.lineno == j + 1), None)
            extra = {"n": number(label), "label": label, "text": text}
            if isinstance(node, ast.ClassDef):
                methods = any(ident(f, m) in calls for m in node.body
                              if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)))
                if not methods and f"{f}:{node.qual}" not in cfg.get("include", []):
                    continue
                s = step(f, i, node.end_lineno, lines, **extra, name=node.qual, key=ident(f, node))
            elif node:
                if ident(f, node) not in calls:
                    continue
                s = function_step(f, node, i, lines, **extra)
            elif j < len(lines) and lines[j].startswith("if __name__"):
                s = step(f, i, len(lines), lines, **extra, entry=True,
                         why=f"You run {cfg['command']}, so Python runs this block.")
            elif lines[i].startswith(" "):
                owners = [n for n in nodes if not isinstance(n, ast.ClassDef) and n.lineno <= i < n.end_lineno]
                owner = max(owners, key=lambda n: n.lineno, default=None)
                if not owner or ident(f, owner) not in calls:
                    continue
                s = step(f, top_of(owner), owner.end_lineno, lines, **extra, hit=i + 1, owner=ident(f, owner),
                         why=f"A step inside {owner.qual}().")
            else:
                after = [top_of(n) for n in tree.body if hasattr(n, "decorator_list") and n.lineno > i]
                end = min([m for m in marks if m > i] + after + [len(lines)])
                s = step(f, i, end, lines, **extra, why="Runs while Python is loading this file.")
                if loaded.get(f):
                    s["from"] = loaded[f][:2]
            steps.append(s)
    steps.sort(key=lambda s: s["n"])
    return steps


def from_trace(files, cfg):
    """Steps numbered in the order things first ran. The code is not changed."""
    steps, parsed = [], {}
    for f, at in order:
        if f not in files:
            continue
        lines, tree, nodes = parsed.setdefault(f, parse(f))
        if at is None:
            end = min([top_of(n) for n in tree.body if hasattr(n, "decorator_list")] + [len(lines)])
            s = step(f, 0, end, lines, text=f"Load {f}", why="Runs while Python is loading this file.")
            if loaded.get(f):
                s["from"] = loaded[f][:2]
        else:
            node = next((n for n in nodes if top_of(n) + 1 == at and not isinstance(n, ast.ClassDef)), None)
            if not node:
                continue
            s = function_step(f, node, top_of(node), lines, text=f"{node.qual}()")
        s["n"] = len(steps) + 1
        s["label"] = label_of(s["n"])
        steps.append(s)
    return steps


def data_of(records):
    """The recorded calls as the page shows them: joined text for a stream, else the last piece."""
    out = []
    for r in records:
        result = r["result"]
        if r["pieces"]:
            how = "Last: "
            if all(p[:1] in "'\"" for p in r["parts"]):
                try:
                    result = repr("".join(ast.literal_eval(p) for p in r["parts"]))
                    how = "Joined: "
                except (ValueError, SyntaxError):
                    pass
            result = f"handed back {r['pieces']} pieces. {how}{result}"
        out.append({"args": r["args"], "result": result})
    return out


# Arguments of library calls that are plumbing, not data.
PLUMBING = {"config", "run_manager", "callbacks", "kwargs", "stop"}


def add_services(steps):
    """Puts each call to an outside service after the last step that had run before it."""
    for (n, f, line), call in sorted(seen.items(), key=lambda x: x[1]["when"]):
        service = services[n]
        holders = [i for i, s in enumerate(steps) if not s.get("service") and s["file"] == f
                   and s["start"] <= s.get("hit", s["start"]) <= line < s["start"] + len(s["code"])]
        if not holders:
            continue
        i = holders[-1] + 1
        while i < len(steps):
            s = steps[i]
            if s.get("service"):
                if s["when"] > call["when"]:
                    break
            elif s.get("hit"):
                if s["file"] == f and s["start"] <= line < s["start"] + len(s["code"]) and s["hit"] > line:
                    break
            elif first_run.get(s.get("key"), call["when"] + 1) > call["when"]:
                break
            i += 1
        count = 1 + sum(1 for s in steps if s.get("service") == service["name"] and not s.get("reply"))
        lane = "service:" + service["name"]
        records = data_of(call["records"])
        out = {"file": f, "name": call["name"], "from": (f, line), "also": [], "service": service["name"],
               "when": call["when"], "label": f"{service['short']}{count}", "start": call["line"],
               "library": call["library"], "lane_from": f, "lane_to": lane, "doc": "", "code": [],
               "text": f"{service['name']}: {call['name']}()", "why": service.get("note", ""),
               "calls": [{"args": [[n, v] for n, v in r["args"] if n not in PLUMBING and v != "None"], "result": None}
                         for r in records]}
        new = [out]
        if call["name"] in service.get("returns", []) and call["returned"]:
            new.append({**out, "reply": True, "label": out["label"] + " back", "lane_from": lane, "lane_to": f,
                        "text": f"{service['name']} replies to {call['name']}()",
                        "calls": [{"args": [], "result": r["result"]} for r in records]})
        steps[i:i] = new


def not_run(cfg, steps):
    """What exists in the project but is not on the page, so a missing path is visible."""
    skip = cfg.get("exclude", [])
    shown = {s.get("key") for s in steps}
    never, unshown, excluded, unloaded = [], [], [], []
    for path in sorted(ROOT.rglob("*.py")):
        f = str(path.relative_to(ROOT))
        hidden = any(p.startswith(".") or p in ("venv", "node_modules", "__pycache__", "site-packages") for p in f.split("/"))
        if hidden or path.resolve() == SCENARIO:
            continue
        if any(x in f for x in skip):
            excluded.append(f)
        elif f not in loaded:
            unloaded.append(f)
        else:
            for node in parse(f)[2]:
                if isinstance(node, ast.ClassDef):
                    continue
                key = ident(f, node)
                if key not in calls:
                    never.append(f"{f}: {node.qual}()")
                elif key not in shown:
                    unshown.append(f"{f}: {node.qual}()")
    return {"Functions that did not run": never, "Ran, but has no numbered comment, so it is not a step": unshown,
            "Files that were never loaded": unloaded, "Left out by the scenario": excluded,
            "Libraries your lines call that have no lane": [f"{k}: {', '.join(sorted(v)[:6])}"
                                                            for k, v in sorted(unlisted.items())]}


def secret_literals(files):
    """Strings the code assigns to a name that sounds like a secret."""
    found = set()
    for f in files:
        for node in ast.walk(parse(f)[1]):
            pairs = []
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                pairs = [(getattr(t, "id", getattr(t, "attr", "")), node.value) for t in targets]
            elif isinstance(node, ast.keyword):
                pairs = [(node.arg or "", node.value)]
            elif isinstance(node, ast.Dict):
                pairs = [(k.value, v) for k, v in zip(node.keys, node.values)
                         if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            for name, value in pairs:
                if not (SECRET_NAME.search(name) and isinstance(value, ast.Constant) and isinstance(value.value, str)
                        and len(value.value) >= 8):
                    continue
                # A bare "token" is often a parser's word, such as a pattern, so it must look like a key.
                if name.lower() == "token" and not (re.fullmatch(r"[A-Za-z0-9._+/=-]+", value.value)
                                                    and re.search(r"\d", value.value)):
                    continue
                found.add(value.value)
    return found


def mask(data, files):
    """Replaces secrets in every string of the page. Returns the data and how many were hidden."""
    values = {v for k, v in os.environ.items() if SECRET_NAME.search(k) and len(v) >= 8} | secret_literals(files)
    found = [0]

    def clean(x):
        if isinstance(x, str):
            for v in sorted(values, key=len, reverse=True):
                if v in x:
                    found[0] += x.count(v)
                    x = x.replace(v, HIDDEN)
            x, n = SECRET_SHAPE.subn(HIDDEN, x)
            found[0] += n
            return x
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [clean(v) for v in x]
        return x

    return clean(data), found[0]


def find_step(steps, at):
    """The index of the step named "file:function", "file:Class.method" or "file:__main__"."""
    f, _, name = at.partition(":")
    exact = [i for i, s in enumerate(steps)
             if s["file"] == f and (s["name"] == name or name == "__main__" and s.get("entry"))]
    if exact:
        return exact[0]
    short = [i for i, s in enumerate(steps) if s["file"] == f and s["name"].split(".")[-1] == name]
    assert short, f"{at} is not a step"
    names = sorted({steps[i]["name"] for i in short})
    assert len(names) == 1, f"{at} could mean {', '.join(names)}. Write the class too."
    return short[0]


def build(cfg):
    """Turns the recorded run into the page."""
    skip = cfg.get("exclude", [])
    files = [f for f in loaded if not any(x in f for x in skip)]
    entry = cfg["entry"]
    files.sort(key=lambda f: (f != entry, f))
    steps = (from_comments if cfg["numbering"] == "comments" else from_trace)(files, cfg)
    assert steps, "No steps. Check that the run reached the code, and that the numbering setting is right."
    add_services(steps)

    # Triggers Python cannot see, such as a browser request: found by text search and labelled as such.
    for at, (f, pattern) in cfg.get("triggers", {}).items():
        s = steps[find_step(steps, at)]
        if s["from"]:
            continue
        line = next((i for i, l in enumerate(lines_of(f), 1) if re.search(pattern, l)), None)
        assert line, f"Trigger pattern {pattern!r} is not in {f}"
        s["from"] = (f, line)
        s["why"] = "Sent from the line below. It was found by text search, because Python cannot trace it."

    # Stages: each begins at the first step of the named function.
    stages = cfg.get("stages") or [["Run", None]]
    starts = sorted(((0 if at is None else find_step(steps, at), title) for title, at in stages), key=lambda x: x[0])
    depth = {}
    for i, s in enumerate(steps):
        s["stage"] = [title for at, title in starts if at <= i][-1]
        s["caller"] = None
        if s["from"]:
            f, line = s["from"]
            src = lines_of(f)
            low = max(0, line - 5)
            s["caller"] = {"file": f, "line": line, "start": low + 1, "code": src[low:line + 4]}
            owners = [j for j in range(i) if steps[j]["file"] == f and not steps[j].get("service")
                      and steps[j]["start"] <= line < steps[j]["start"] + len(steps[j]["code"])]
            depth[i] = depth.get(owners[-1], 0) + 1 if owners else 0
        elif s.get("hit"):
            owners = [j for j in range(i) if steps[j].get("key") == s["owner"]]
            depth[i] = depth.get(owners[-1], 0) + 1 if owners else 0
        s["depth"] = min(depth.get(i, 0), 6)
        if not s.get("service"):
            s["calls"] = data_of(s["calls"])

    missing = not_run(cfg, steps)
    given = cfg.get("lanes", {})
    own = list(dict.fromkeys(s["file"] for s in steps if not s.get("service")))
    lanes = [["you", *cfg.get("you", ["You", "who starts it"]), "#546e7a"]]
    for i, f in enumerate([f for f in given if f in own] + [f for f in own if f not in given]):
        sub, colour = given.get(f, [str(Path(f).parent) if "/" in f else "project root", PALETTE[i % len(PALETTE)]])
        lanes.append([f, Path(f).name, sub, colour])
    for service in services:
        lane = "service:" + service["name"]
        if any(s.get("service") == service["name"] for s in steps) and lane not in [x[0] for x in lanes]:
            lanes.append([lane, service["name"], service["sub"], service["colour"]])
    for s in steps:
        for private in ("key", "owner", "from", "when", "n"):
            s.pop(private, None)

    data = {"title": cfg["title"], "steps": steps, "lanes": lanes, "notrun": missing,
            "phases": {title: STAGE_COLOURS[i % len(STAGE_COLOURS)] for i, (title, _) in enumerate(stages)}}
    data, hidden = mask(data, files)
    out = ROOT / cfg["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TEMPLATE.read_text().replace("__DATA__", json.dumps(data).replace("</", "<\\/")))
    print(f"{len(data['steps'])} steps -> {out}")
    for s in data["steps"]:
        c = s["caller"]
        by = f"{c['file']}:{c['line']} {c['code'][c['line'] - c['start']].strip()[:60]}" if c else "-"
        print(s["label"], "  " * s["depth"] + (s["name"] or s["text"][:40]), "|", s["file"], "<-", by)
    for title, items in data["notrun"].items():
        if items:
            print(f"{title} ({len(items)}): {'; '.join(items[:12])}{' ...' if len(items) > 12 else ''}")
    print(f"Secrets hidden: {hidden}. Read the page before sharing it, because masking can miss some.")


def main():
    """Sets up a safe environment, runs the project under the recorder, then builds the page."""
    scenario = runpy.run_path(str(SCENARIO))
    cfg, drive = scenario["CONFIG"], scenario.get("drive")
    options.update(values=bool(cfg.get("values")), keep=cfg.get("keep_calls", 3), describe=scenario.get("describe"))
    mine = cfg.get("services", [])
    replaced = {s["name"] for s in mine}
    services.extend(mine)
    if cfg.get("auto_services", True):
        services.extend(s for s in KNOWN_SERVICES if s["name"] not in replaced)
    tmp = tempfile.mkdtemp(prefix="walkthrough-")
    for key, value in cfg.get("env", {}).items():
        os.environ[key] = value.replace("{tmp}", tmp)
    sys.path.insert(0, str(ROOT))
    sys.argv = [cfg["entry"], *[a.replace("{tmp}", tmp) for a in cfg.get("argv", [])]]

    def finish(code):
        sys.setprofile(None)
        threading.setprofile(None)
        if code == 0:
            try:
                build(cfg)
            except BaseException:
                traceback.print_exc()
                code = 1
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)

    def driver():
        sys.setprofile(None)
        try:
            drive(tmp)
        except BaseException:
            traceback.print_exc()
            finish(1)
        finish(0)

    if drive:
        threading.Thread(target=driver, daemon=True).start()
    threading.setprofile(watch)
    sys.setprofile(watch)
    code = 0
    try:
        if cfg.get("module"):
            runpy.run_module(cfg["module"], run_name="__main__", alter_sys=True)
        else:
            runpy.run_path(str(ROOT / cfg["entry"]), run_name="__main__")
    except SystemExit as stop:
        code = 0 if stop.code in (None, 0) else 1
    except BaseException:
        traceback.print_exc()
        code = 1
    if drive and code == 0:
        threading.Event().wait()  # The driver ends the process when it is done.
    finish(code)


main()
