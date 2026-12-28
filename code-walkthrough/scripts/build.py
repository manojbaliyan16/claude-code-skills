"""Runs a project's real entry point, records every call, and writes the step-through page.

Usage (from the project folder, with the project's own Python):
    python build.py SCENARIO.py

SCENARIO.py defines CONFIG (a dict) and, for programs that wait for input such as servers, drive().
Every caller line on the page comes from the recorded run. Nothing is filled in by hand.
"""
import ast, json, os, re, runpy, sys, tempfile, threading, traceback
from pathlib import Path

SCENARIO = Path(sys.argv[1]).resolve()
ROOT = Path.cwd().resolve()
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template.html"
SKIP = ("/.venv/", "/venv/", "/site-packages/", "/.archify/", "/node_modules/")
PALETTE = ["#1565c0", "#6a1b9a", "#6d4c41", "#00838f", "#2e7d32", "#558b2f", "#827717", "#a0522d",
           "#ad1457", "#4e342e", "#283593", "#ef6c00", "#455a64"]
STAGE_COLOURS = ["#3949ab", "#00796b", "#0d63d6", "#1b7f3b", "#7b1fe0", "#c2185b", "#d84315"]
MARK = re.compile(r"^\s*# (\([0-9]+\)|[\u2460-\u2473\u3251-\u325f\u32b1-\u32bf]) (.*)$")
calls, loaded, order = {}, {}, []
# Outside services (a model, a database): which to watch, what was seen, and when each function first ran.
services, seen, first_run, clock = [], {}, {}, [0]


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


def project_caller(frame):
    """The nearest project frame above this one, or None."""
    back = frame.f_back
    while back and not rel(back.f_code):
        back = back.f_back
    return back


def watch_service(frame):
    """Records a call from a project line into a watched library, once for each line."""
    code = frame.f_code
    for n, service in enumerate(services):
        if code.co_name in service["functions"] and service["path"] in code.co_filename:
            back = project_caller(frame)
            if not back:
                return
            key = (n, rel(back.f_code), back.f_lineno)
            if key not in seen:
                clock[0] += 1
                library = code.co_filename.split("site-packages/")[-1]
                seen[key] = (clock[0], code.co_name, library, code.co_firstlineno)
            return


def watch(frame, event, arg):
    """Records who called each project function, which line imported each file, and the order."""
    if event != "call":
        return
    if not (f := rel(frame.f_code)):
        if services:
            watch_service(frame)
        return
    back = frame.f_back
    while back and not rel(back.f_code):
        back = back.f_back
    src = (rel(back.f_code), back.f_lineno, back.f_code.co_name) if back else None
    name = frame.f_code.co_name
    if name == "<module>":
        if f not in loaded:
            loaded[f] = src
            order.append((f, None))
    elif not name.startswith("<"):
        if (f, name) not in calls:
            clock[0] += 1
            first_run[(f, name)] = clock[0]
            calls[(f, name)] = []
            order.append((f, name))
        if src and src not in calls[(f, name)]:
            calls[(f, name)].append(src)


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
    """A file's lines, tree and definitions."""
    lines = lines_of(f)
    tree = ast.parse("\n".join(lines))
    return lines, tree, [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]


def step(f, start, end, lines, **more):
    """One step, holding the code from start to end without trailing blank lines."""
    while end > start and not lines[end - 1].strip():
        end -= 1
    return {"file": f, "name": "", "from": None, "also": [], "why": "", "start": start + 1, "code": lines[start:end], **more}


def called(f, name, out):
    """Fills in who called a function, as recorded."""
    src = calls.get((f, name)) or []
    if src:
        out["from"] = src[0][:2]
        out["also"] = [f"{a}:{b} in {c}()" for a, b, c in src[1:]]
    else:
        out["why"] = "No line in this project calls it. A library does."
    return out


def from_comments(files, cfg):
    """Steps taken from numbered comments in the code, for the blocks that ran."""
    steps, shown = [], set()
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
                methods = any((f, m.name) in calls for m in node.body if hasattr(m, "name"))
                if not methods and f"{f}:{node.name}" not in cfg.get("include", []):
                    continue
                s = step(f, i, node.end_lineno, lines, **extra, name=node.name)
            elif node:
                if (f, node.name) not in calls:
                    continue
                shown.add((f, node.name))
                s = called(f, node.name, step(f, i, node.end_lineno, lines, **extra, name=node.name))
            elif j < len(lines) and lines[j].startswith("if __name__"):
                s = step(f, i, len(lines), lines, **extra, why=f"You run {cfg['command']}, so Python runs this block.", entry=True)
            elif lines[i].startswith(" "):
                owners = [n for n in nodes if not isinstance(n, ast.ClassDef) and n.lineno <= i < n.end_lineno]
                owner = max(owners, key=lambda n: n.lineno, default=None)
                if not owner or (f, owner.name) not in calls:
                    continue
                s = step(f, owner.lineno - 1, owner.end_lineno, lines, **extra, hit=i + 1, why=f"A step inside {owner.name}().")
            else:
                after = [top_of(n) for n in tree.body if hasattr(n, "decorator_list") and n.lineno > i]
                end = min([m for m in marks if m > i] + after + [len(lines)])
                s = step(f, i, end, lines, **extra, why="Runs while Python is loading this file.")
                if loaded.get(f):
                    s["from"] = loaded[f][:2]
            steps.append(s)
    missing = sorted(f"{f}:{n}" for f, n in calls if f in files and (f, n) not in shown)
    if missing:
        print("Ran, but has no numbered comment, so it is not a step:", ", ".join(missing))
    steps.sort(key=lambda s: s["n"])
    return steps


def from_trace(files, cfg):
    """Steps numbered in the order things first ran. The code is not changed."""
    steps = []
    for f, name in order:
        if f not in files:
            continue
        lines, tree, nodes = parse(f)
        if name is None:
            end = min([top_of(n) for n in tree.body if hasattr(n, "decorator_list")] + [len(lines)])
            s = step(f, 0, end, lines, text=f"Load {f}", why="Runs while Python is loading this file.")
            if loaded.get(f):
                s["from"] = loaded[f][:2]
        else:
            node = next((n for n in nodes if n.name == name and not isinstance(n, ast.ClassDef)), None)
            if not node:
                continue
            doc = (ast.get_docstring(node) or "").split("\n")[0]
            s = called(f, name, step(f, top_of(node), node.end_lineno, lines, name=name, text=doc or f"{name}()"))
        s["n"] = len(steps) + 1
        s["label"] = label_of(s["n"])
        steps.append(s)
    return steps


def add_services(steps):
    """Puts each call to an outside service after the last step that had run before it."""
    for (n, f, line), (when, name, library, at) in sorted(seen.items(), key=lambda x: x[1][0]):
        service = services[n]
        holders = [i for i, s in enumerate(steps) if s["file"] == f and s["start"] <= s.get("hit", s["start"]) <= line
                   and line < s["start"] + len(s["code"])]
        if not holders:
            continue
        i = holders[-1] + 1
        while i < len(steps):
            s = steps[i]
            if s.get("service"):
                if s["when"] > when:
                    break
            elif s.get("hit"):
                if s["file"] == f and s["start"] <= line < s["start"] + len(s["code"]) and s["hit"] > line:
                    break
            elif first_run.get((s["file"], s["name"]), when + 1) > when:
                break
            i += 1
        count = 1 + sum(1 for s in steps if s.get("service") == service["name"] and not s.get("reply"))
        lane = "service:" + service["name"]
        out = {"file": f, "name": name, "from": (f, line), "also": [], "service": service["name"], "when": when,
               "label": f"{service['short']}{count}", "n": 0, "start": at, "library": library,
               "lane_from": f, "lane_to": lane, "text": f"{service['name']}: {name}()",
               "why": service.get("note", ""), "code": []}
        new = [out]
        if name in service.get("returns", []):
            new.append({**out, "reply": True, "label": out["label"] + " back", "lane_from": lane, "lane_to": f,
                        "text": f"{service['name']} replies to {name}()"})
        steps[i:i] = new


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
    for s in steps:
        found = cfg.get("triggers", {}).get(f"{s['file']}:{s['name']}")
        if found and not s["from"]:
            f, pattern = found
            line = next((i for i, l in enumerate(lines_of(f), 1) if re.search(pattern, l)), None)
            assert line, f"Trigger pattern {pattern!r} is not in {f}"
            s["from"] = (f, line)
            s["why"] = "Sent from the line below. It was found by text search, because Python cannot trace it."

    # Stages: each begins at the first step of the named function.
    stages = cfg.get("stages") or [["Run", None]]
    starts = []
    for title, at in stages:
        if at is None:
            starts.append((0, title))
        else:
            hit = [i for i, s in enumerate(steps) if f"{s['file']}:{s['name'] or ('__main__' if s.get('entry') else '')}" == at]
            assert hit, f"Stage {title!r}: {at} is not a step"
            starts.append((hit[0], title))
    depth = {}
    for i, s in enumerate(steps):
        s["stage"] = [title for at, title in sorted(starts, key=lambda x: x[0]) if at <= i][-1]
        s["caller"] = None
        if s["from"]:
            f, line = s["from"]
            src = lines_of(f)
            low = max(0, line - 5)
            s["caller"] = {"file": f, "line": line, "start": low + 1, "code": src[low:line + 4]}
            owner = [o for o in steps[:i] if o["file"] == f and o["start"] <= line < o["start"] + len(o["code"])]
            depth[i] = depth.get(steps.index(owner[-1]), 0) + 1 if owner else 0
        elif s.get("hit"):
            owner = [o for o in steps[:i] if o["file"] == s["file"] and o["name"] and o["start"] < s["hit"]]
            depth[i] = depth.get(steps.index(owner[-1]), 0) + 1 if owner else 0
        s["depth"] = min(depth.get(i, 0), 6)

    given = cfg.get("lanes", {})
    used = {s["file"] for s in steps if not s.get("service")}
    ids = [f for f in given if f in used] + [f for f in dict.fromkeys(s["file"] for s in steps if not s.get("service")) if f not in given]
    lanes = [["you", *cfg.get("you", ["You", "who starts it"]), "#546e7a"]]
    for i, f in enumerate(ids):
        sub, colour = given.get(f, [str(Path(f).parent) if "/" in f else "project root", PALETTE[i % len(PALETTE)]])
        lanes.append([f, Path(f).name, sub, colour])
    for service in services:
        if any(s.get("service") == service["name"] for s in steps):
            lanes.append(["service:" + service["name"], service["name"], service["sub"], service["colour"]])
    data = {"title": cfg["title"], "steps": steps, "lanes": lanes,
            "phases": {title: STAGE_COLOURS[i % len(STAGE_COLOURS)] for i, (title, _) in enumerate(stages)}}
    out = ROOT / cfg["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TEMPLATE.read_text().replace("__DATA__", json.dumps(data).replace("</", "<\\/")))
    print(f"{len(steps)} steps -> {out}")
    for s in steps:
        c = s["caller"]
        by = f"{c['file']}:{c['line']} {c['code'][c['line'] - c['start']].strip()[:60]}" if c else "-"
        print(s["label"], "  " * s["depth"] + (s["name"] or s["text"][:40]), "|", s["file"], "<-", by)


def main():
    """Sets up a safe environment, runs the project under the recorder, then builds the page."""
    scenario = runpy.run_path(str(SCENARIO))
    cfg, drive = scenario["CONFIG"], scenario.get("drive")
    services.extend(cfg.get("services", []))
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
