#!/usr/bin/env python3
"""Validate a lesson-page draft and, only if everything passes, deliver it.

    validate.py <workdir>
    validate.py <workdir> --deliver <target.html> [--replace]

Stdlib only. Needs Chrome or Chromium (override with the CHROME variable).
"""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import inventory  # noqa: E402

FAILS, WARNS = [], []
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SLICE = 2200


def fail(check, msg):
    FAILS.append(f"[{check}] {msg}")


def warn(check, msg):
    WARNS.append(f"[{check}] {msg}")


def squash(text):
    return " ".join(text.split())


class Page(HTMLParser):
    """Collects ids, links, code blocks, sections, simulators and visible text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.ids, self.anchors, self.externals = [], [], [], []
        self.pres, self.sections, self.sims, self.text = [], [], [], []
        self.pre = None
        self.skip = 0
        self.section, self.section_text = None, {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.append(a["id"])
        if tag == "a" and (a.get("href") or "").startswith("#"):
            self.anchors.append(a["href"][1:])
        for key in ("src", "href"):
            value = a.get(key) or ""
            if value.startswith(("http:", "https:", "//")) and tag != "a":
                self.externals.append(value)
        classes = (a.get("class") or "").split()
        if tag == "section":
            self.sections.append(a.get("id"))
            self.section = a.get("id")
        if "sim" in classes:
            self.sims.append(a.get("id"))
        if tag == "pre":
            self.pre = {"attrs": a, "text": ""}
        if tag in ("script", "style", "pre"):
            self.skip += 1
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == "section":
            self.section = None
        if not self.stack or self.stack[-1] != tag:
            fail("html", f"unexpected </{tag}> near line {self.getpos()[0]} (open: {self.stack[-3:]})")
            if tag in self.stack:
                while self.stack.pop() != tag:
                    pass
        else:
            self.stack.pop()
        if tag == "pre" and self.pre:
            self.pres.append(self.pre)
            self.pre = None
        if tag in ("script", "style", "pre"):
            self.skip -= 1

    def handle_data(self, data):
        if self.section and (self.pre is not None or not self.skip):
            self.section_text.setdefault(self.section, []).append(data)
        if self.pre is not None:
            self.pre["text"] += data
        elif not self.skip:
            self.text.append(data)


def load_sources(work, meta):
    root = (work / meta.get("source_root", ".")).resolve()
    sources = {}
    names = list(meta.get("sources", []))
    if isinstance(meta.get("inventory"), dict):
        names += [os.path.relpath(f, root) for f in inventory.collect(work, meta)[1]]
        names += meta["inventory"].get("reference", [])
    for name in dict.fromkeys(names):
        path = root / name
        if not path.is_file():
            fail("sources", f"missing source file: {path}")
            continue
        suffix = path.suffix.lower()
        if suffix in (".pdf", ".docx", ".pptx", ".xlsx", ".zip", ".png", ".jpg", ".jpeg"):
            fail("sources", f"{name} is binary: convert or unzip it to text and list the text file")
            continue
        text = path.read_text(errors="replace")
        if suffix == ".ipynb":
            parts = []
            for cell in json.loads(text)["cells"]:
                parts.append("".join(cell.get("source", "")))
                for out in cell.get("outputs", []):
                    parts.append("".join(out.get("text", "") or out.get("data", {}).get("text/plain", "")))
            text = "\n".join(parts)
        if suffix in (".html", ".htm"):
            text = re.sub(r"<(style|script)\b.*?</\1>", " ", text, flags=re.S)
            text = html.unescape(re.sub(r"<[^>]+>", "", text))
        sources[name] = text
    if not sources:
        fail("sources", "page.json lists no readable sources")
    return sources


def check_static(draft_text, page, work):
    if page.stack:
        fail("html", f"unclosed tags: {page.stack}")
    for dup in sorted({i for i in page.ids if page.ids.count(i) > 1}):
        fail("html", f"duplicate id: {dup}")
    for anchor in page.anchors:
        if anchor not in page.ids:
            fail("html", f"link to missing #{anchor}")
    js_file = work / "page.js"
    js = js_file.read_text() if js_file.exists() else ""
    for ref in sorted(set(re.findall(r"""(?:getElementById|(?<![\w$])\$)\(\s*['"]([\w-]+)['"]\s*\)""", js))):
        if ref not in page.ids:
            fail("js", f"page.js refers to id '{ref}' which is not in the page")
    if re.search(r"\b(fetch|XMLHttpRequest|WebSocket|sendBeacon)\b", js) or re.search(r"\bimport\s*[\(\{]", js):
        fail("external", "page.js makes network calls or imports")
    for url in page.externals:
        fail("external", f"external resource: {url}")
    own = "".join((work / n).read_text() for n in ("body.html", "page.js") if (work / n).exists())
    own += json.loads((work / "page.json").read_text())["title"]
    if "\u2014" in own or "&mdash;" in own:
        fail("style", "em-dash found")
    emoji = sorted(set(re.findall("[\U0001F000-\U0001FAFF\u2600-\u27BF]", html.unescape(own))))
    if emoji:
        fail("style", f"emoji or symbol icons found: {' '.join(emoji)}")
    for hit in re.findall(r"\bTODO\b|\bTBD\b|\bFIXME\b|(?i:lorem ipsum)|\[(?:topic|audience|outcomes?|mood|paste)[^\]]*\]", own):
        fail("placeholder", f"leftover placeholder: {hit}")


def code_line(line):
    return squash(re.sub(r"(^|\s+)#.*$", "", line))


def plain(text):
    """Text as compared between a claim and the page: one space between words."""
    return squash(text).lower()


def check_claims_on_page(page, claims):
    """Each claim must quote the sentence it supports, so a reviewer can compare the two."""
    for claim in claims:
        label = claim.get("claim", "?")[:70]
        sentence = plain(claim.get("on_page", ""))
        if len(sentence) < 12:
            fail("claims", f"give 'on_page', the exact sentence from the page, for claim: {label}")
        elif sentence not in plain(" ".join(page.section_text.get(claim.get("section"), []))):
            fail("claims", f"'on_page' text is not in section '{claim.get('section')}' for claim: {label}")
    # Sentences nobody has sourced are listed, not failed: headings and instructions need no claim.
    cited = [plain(c.get("on_page", "")) for c in claims if c.get("on_page")]
    loose = []
    for section, parts in page.section_text.items():
        for sentence in re.split(r"(?<=[.!?])\s+", squash(" ".join(parts))):
            low = sentence.lower()
            if len(low.split()) >= 7 and low.endswith((".", "!", "?")) and not any(low in c or c in low for c in cited):
                loose.append(f"{section}: {sentence[:80]}")
    if loose:
        warn("unsourced", f"{len(loose)} sentences have no claim, check each by eye, e.g. " + " | ".join(loose[:5]))


def check_grounding(page, work, meta, sources):
    for n, pre in enumerate(page.pres, 1):
        attrs, label = pre["attrs"], f"code block {n}"
        adapted, name = attrs.get("data-adapted"), attrs.get("data-source")
        if adapted:
            warn("code", f"{label} is adapted, check by eye: {adapted}")
            if name is None:
                for line in pre["text"].splitlines():
                    if code_line(line):
                        warn("code", f"{label} unsourced line: {line.strip()[:90]}")
                continue
        if name not in sources:
            fail("code", f"{label} needs data-source=\"<listed source>\" or data-adapted=\"<what changed>\"")
            continue
        real = {code_line(line) for line in sources[name].splitlines()}
        for line in pre["text"].splitlines():
            if code_line(line) and code_line(line) not in real:
                (warn if adapted else fail)("code", f"{label}: line not in {name}: {line.strip()[:90]}")

    claims_file = work / "claims.json"
    claims = json.loads(claims_file.read_text()) if claims_file.exists() else []
    if not claims:
        fail("claims", "claims.json is missing or empty")
    for claim in claims:
        source, quote = claim.get("source"), squash(claim.get("quote", ""))
        label = claim.get("claim", "?")[:70]
        if claim.get("section") not in page.sections:
            fail("claims", f"unknown section for claim: {label}")
        if source not in sources:
            fail("claims", f"unlisted source '{source}' for claim: {label}")
        elif len(quote) < 12 or quote not in squash(sources[source]):
            fail("claims", f"quote not found in {source} for claim: {label}")
    check_claims_on_page(page, claims)
    covered = {c.get("section") for c in claims}
    for section in page.sections:
        if not section:
            fail("claims", "every <section> needs an id")
        elif section not in covered and section not in meta.get("sections_without_claims", []):
            fail("claims", f"section '{section}' has no claim in claims.json")

    known = " ".join(sources.values()).replace(",", "")
    authored = meta.get("authored_numbers", {})
    visible = " ".join(page.text).replace(",", "")
    for number in sorted(set(re.findall(r"\d+(?:\.\d+)?", visible))):
        if len(number) > 1 and number not in authored and not re.search(rf"(?<![\d.]){re.escape(number)}(?!\d)", known):
            fail("numbers", f"'{number}' is on the page but in no source (fix it, or explain it in authored_numbers)")


HARNESS_HEAD = """<style>.reveal{opacity:1!important;transform:none!important;transition:none!important}</style>
<script>window.__errors=[];addEventListener('error',e=>__errors.push(e.message+' @'+e.lineno));
addEventListener('unhandledrejection',e=>__errors.push('promise: '+e.reason));
const __ce=console.error;console.error=(...a)=>{__errors.push('console: '+a.join(' '));__ce(...a)};</script>"""

HARNESS = r"""<script>
(async()=>{
const results=[],low=new Map(),clipped=new Set();
const q=s=>{const e=document.querySelector(s);if(!e)throw new Error('no element '+s);return e;};
const click=s=>q(s).click();
const set=(s,v)=>{const e=q(s);if(e.type==='checkbox')e.checked=v;else e.value=v;['input','change'].forEach(t=>e.dispatchEvent(new Event(t,{bubbles:true})));};
const clean=s=>String(s).replace(/\s+/g,' ').trim();
const text=s=>clean(q(s).textContent);
const count=s=>document.querySelectorAll(s).length;
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const test=(sim,name,actual,expected)=>results.push({sim,name,ok:clean(actual)===clean(expected),actual:clean(actual),expected:clean(expected)});
const rgb=s=>(s.match(/rgba?\([^)]*\)/g)||[]).map(c=>c.match(/[\d.]+/g).map(Number));
const lum=c=>{const [r,g,b]=c.slice(0,3).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*r+.7152*g+.0722*b;};
function contrast(){
  document.querySelectorAll('body *').forEach(el=>{
    if(el.closest('script,style,option,:disabled')||![...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())||!el.getClientRects().length)return;
    let scrolls=false;
    for(let p=el;p&&p!==document.body;p=p.parentElement)if(/auto|scroll/.test(getComputedStyle(p).overflowX))scrolls=true;
    const box=el.getBoundingClientRect();
    if(!scrolls&&box.width&&(box.right>innerWidth+1||box.left<-1))clipped.add(el.tagName.toLowerCase()+' "'+clean(el.textContent).slice(0,40)+'"');
    const fg=rgb(getComputedStyle(el).color)[0];if(!fg||(fg[3]??1)<.5)return;
    let bg=null;
    for(let p=el;p&&!bg;p=p.parentElement){
      const s=getComputedStyle(p);
      if(s.backgroundImage.startsWith('linear-gradient'))bg=rgb(s.backgroundImage).filter(c=>(c[3]??1)>.5);
      if(!bg||!bg.length){const c=rgb(s.backgroundColor)[0];bg=c&&(c[3]??1)>.5?[c]:null;}
    }
    const ratio=Math.min(...(bg||[[255,255,255]]).map(b=>{const [x,y]=[lum(fg),lum(b)].sort((m,n)=>n-m);return (x+.05)/(y+.05);}));
    if(ratio<4.5){const key=el.tagName.toLowerCase()+(el.className?'.'+String(el.className).split(' ')[0]:'')+' "'+clean(el.textContent).slice(0,40)+'"';low.set(key,+ratio.toFixed(2));}
  });
}
await wait(200);
const tiny=new Set();
document.querySelectorAll('svg text').forEach(t=>{const m=t.getScreenCTM();if(!m||!t.getClientRects().length)return;const px=parseFloat(getComputedStyle(t).fontSize)*m.a;if(px<8)tiny.add('"'+clean(t.textContent).slice(0,30)+'" '+px.toFixed(1)+'px');});
contrast();
try{ /*TESTS*/ }catch(e){__errors.push('tests.js: '+e.message);}
contrast();
for(const b of document.querySelectorAll('.sim button'))if(!b.disabled){b.click();}
for(const e of document.querySelectorAll('.sim input,.sim textarea,.sim select'))['input','change'].forEach(t=>e.dispatchEvent(new Event(t,{bubbles:true})));
await wait(2500);
contrast();
parent.postMessage({errors:__errors,results,clipped:[...clipped],tiny:[...tiny],low:[...low],width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight},'*');
})();
</script>"""


def find_chrome():
    options = [os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    options += [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")]
    return next((o for o in options if o and Path(o).exists()), None)


def chrome(binary, *args):
    cmd = [binary, "--headless", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=30000", *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180).stdout


def check_browser(draft_text, page, work, meta):
    binary = find_chrome()
    if not binary:
        fail("browser", "Chrome/Chromium not found. Set CHROME. Nothing can be delivered without it.")
        return
    tests_file = work / "tests.js"
    tests = tests_file.read_text() if tests_file.exists() else ""
    shots = work / "shots"
    shutil.rmtree(shots, ignore_errors=True)
    shots.mkdir()
    probe = draft_text.replace("<head>", "<head>" + HARNESS_HEAD, 1)
    (shots / "probe.html").write_text(probe.replace("</body>", HARNESS.replace("/*TESTS*/", tests) + "</body>"))
    (shots / "view.html").write_text(probe)
    nav = probe.replace('<div id="topnav">', '<div id="topnav" class="show">')
    (shots / "nav.html").write_text(nav)

    for width in (390, 1200):
        wrap = shots / "wrap.html"
        wrap.write_text(
            f'<body><iframe src="probe.html" style="width:{width}px;height:900px;border:0"></iframe><pre id="R"></pre>'
            "<script>onmessage=e=>R.textContent=JSON.stringify(e.data)</script>"
        )
        dom = chrome(binary, f"--window-size={max(width + 40, 500)},1000", "--dump-dom", wrap.as_uri())
        found = re.search(r'<pre id="R">(.+?)</pre>', dom, re.S)
        if not found:
            fail("browser", f"no result at {width}px (script crashed or hung)")
            continue
        data = json.loads(html.unescape(found.group(1)))
        for error in data["errors"]:
            fail("js", f"{width}px: {error}")
        for r in data["results"]:
            if not r["ok"]:
                fail("test", f"{width}px {r['sim']} / {r['name']}: expected '{r['expected']}' got '{r['actual']}'")
        tested = {r["sim"] for r in data["results"]}
        for sim in page.sims:
            if not sim or sim not in tested:
                fail("test", f"simulator '{sim}' has no assertion in tests.js (each .sim needs an id and a test)")
        if data["width"] > width:
            fail("layout", f"page is {data['width']}px wide in a {width}px screen")
        for element in data["clipped"][:8]:
            fail("layout", f"{width}px text runs off screen: {element}")
        for element in data["tiny"][:8]:
            fail("layout", f"{width}px drawing text too small to read: {element}")
        low = 0
        for element, ratio in data["low"]:
            if ratio < 3:
                fail("contrast", f"{width}px {ratio}:1 {element}")
            else:
                low += 1
        if low:
            warn("contrast", f"{width}px: {low} text styles between 3:1 and 4.5:1")

        window = max(width, 500)
        for n, top in enumerate(range(0, data["height"], SLICE), 1):
            wrap.write_text(
                f'<body style="margin:0;overflow:hidden"><iframe src="view.html" scrolling="no" style="position:absolute;'
                f'top:-{top}px;width:{width}px;height:{data["height"]}px;border:0"></iframe>'
            )
            chrome(binary, f"--window-size={window},{min(SLICE, data['height'] - top)}",
                   f"--screenshot={shots}/{width}-{n:02d}.png", wrap.as_uri())
        wrap.write_text(f'<body style="margin:0"><iframe src="nav.html" style="width:{width}px;height:200px;border:0"></iframe>')
        chrome(binary, f"--window-size={window},200", f"--screenshot={shots}/{width}-nav.png", wrap.as_uri())
    end_states(probe, page, meta, binary, shots)
    for scratch in shots.glob("*.html"):
        scratch.unlink()


def check_coverage(page, work, meta):
    """Every inventory item and every hand-added topic is on the page, or skipped with a reason."""
    file = work / "coverage.json"
    coverage = json.loads(file.read_text()) if file.exists() else {}
    items = []
    if isinstance(meta.get("inventory"), dict):
        items, _ = inventory.collect(work, meta)
    elif meta.get("inventory") is False:
        if len(meta.get("inventory_off_reason", "")) < 15:
            fail("coverage", "inventory is off: give inventory_off_reason")
    elif any(Path(s).suffix.lower() in inventory.CODE for s in meta.get("sources", [])):
        fail("coverage", 'code is a source: set "inventory" in page.json (or false with inventory_off_reason)')
    items += coverage.get("extra", [])
    if not items:
        return
    marks = coverage.get("items", {})
    missing, skipped = [], {}
    for item in items:
        key = item.get("id", "?")
        mark = marks.get(key) or item
        if mark.get("skip"):
            if len(mark["skip"]) < 15:
                fail("coverage", f"skip reason too short: {key}")
            skipped.setdefault(mark["skip"], []).append(key)
            continue
        section = mark.get("section")
        if section not in page.sections:
            missing.append(key)
            continue
        body = squash(" ".join(page.section_text.get(section, []))).lower()
        shows = squash(mark.get("shows", "")).lower()
        if item.get("kind") in ("function", "class", "constant", "setting", "route", "dependency", "error"):
            name = squash(item["name"]).lower()
            if not re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", body):
                fail("coverage", f"{key}: '{item['name']}' does not appear in section '{section}'")
        elif len(shows) < 8 or shows not in body:
            fail("coverage", f"{key}: 'shows' must be at least 8 characters found in section '{section}'")
    for key in missing[:25]:
        fail("coverage", f"not on the page: {key}")
    if len(missing) > 25:
        fail("coverage", f"... and {len(missing) - 25} more (see inventory.json)")
    for reason, keys in skipped.items():
        warn("coverage", f"skipped {len(keys)} ({reason}): {', '.join(keys[:6])}")
    print(f"coverage: {len(items) - len(missing) - sum(map(len, skipped.values()))} of {len(items)} items on the page")


def check_provenance(draft_text, page, work, meta, sources):
    """No private paths, no hand-written 'sources', and report wording copied from a reference."""
    for hit in sorted(set(re.findall(r"(?:/Users/|/home/|[A-Z]:\\Users\\)[\w.-]+", draft_text))):
        fail("private", f"local path on the page: {hit}")
    root = (work / meta.get("source_root", ".")).resolve()
    for name in meta.get("sources", []):
        if work in (root / name).resolve().parents:
            script = meta.get("generated", {}).get(name)
            if not script or not (work / script).is_file():
                fail("sources", f"{name} was written in the work folder: list the script that generated it in page.json 'generated'")
    words = lambda t: re.findall(r"[a-z0-9']+", t.lower())
    mine = words(" ".join(page.text))
    for ref in (meta.get("inventory") or {}).get("reference", []):
        theirs = words(sources.get(ref, ""))
        grams = {tuple(theirs[i:i + 8]) for i in range(len(theirs) - 7)}
        hits, i = [], 0
        while i <= len(mine) - 8:
            if tuple(mine[i:i + 8]) in grams:
                hits.append(" ".join(mine[i:i + 8]))
                i += 8
            else:
                i += 1
        if hits:
            warn("copying", f"{len(hits)} runs of 8 words shared with {Path(ref).name}, e.g. '{hits[0]}'. Reword them.")


def end_states(probe, page, meta, binary, shots):
    """Screenshot every demo after it has been used, since faults hide in the finished state."""
    default = "for(let i=0;i<20;i++){const b=s.querySelector('button:not(.ghost):not(:disabled)');if(b)b.click();}"
    states = {sim: (sim, default) for sim in page.sims if sim}
    states.update({name: tuple(value) for name, value in meta.get("end_states", {}).items()})
    for name, (sim, actions) in states.items():
        script = ("<script>addEventListener('load',()=>setTimeout(()=>{const s=document.getElementById(" + json.dumps(sim) + ");"
                  "const click=q=>document.querySelector(q).click(),set=(q,v)=>{const e=document.querySelector(q);e.value=v;"
                  "['input','change'].forEach(t=>e.dispatchEvent(new Event(t,{bubbles:true})));};"
                  + actions + ";document.body.innerHTML='';document.body.append(s);document.body.style.padding='8px';},300));</script>")
        state = shots / f"state-{name}.html"
        state.write_text(probe.replace("</body>", script + "</body>"))
        chrome(binary, "--window-size=800,1600", f"--screenshot={shots}/end-{name}.png", state.as_uri())


def review_problems(work, sha):
    review_file = work / "review.json"
    if not review_file.exists():
        return ["review.json is missing"]
    review = json.loads(review_file.read_text())
    problems = []
    if review.get("sha") != sha:
        problems.append(f"review.json is for another draft (current sha {sha})")
    notes = review.get("screenshots", {})
    for shot in sorted((work / "shots").glob("*.png")):
        if len(notes.get(shot.name, "").strip()) < 10:
            problems.append(f"no review note for {shot.name}")
    given = [n.strip() for n in notes.values()]
    if len(given) != len(set(given)):
        problems.append("screenshot notes are repeated: say what each image shows")
    claims_file = work / "claims.json"
    claims = json.loads(claims_file.read_text()) if claims_file.exists() else []
    verdicts = review.get("claims", {})
    for claim in claims:
        sentence = claim.get("on_page", "")
        verdict = verdicts.get(sentence, {})
        if verdict.get("verdict") != "agrees" or len(verdict.get("note", "").strip()) < 10:
            problems.append(f"review.json claims needs verdict 'agrees' and a note for: {sentence[:70]}")
    if len(review.get("claims_reread", "").strip()) < 20:
        problems.append("claims_reread must say what the second read of prose against sources found")
    return problems


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--deliver", type=Path)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    work = args.workdir.resolve()
    draft_text = (work / "draft.html").read_text()
    meta = json.loads((work / "page.json").read_text())

    page = Page()
    page.feed(draft_text)
    page.close()
    sources = load_sources(work, meta)
    check_static(draft_text, page, work)
    check_grounding(page, work, meta, sources)
    check_coverage(page, work, meta)
    check_provenance(draft_text, page, work, meta, sources)
    check_browser(draft_text, page, work, meta)

    sha = hashlib.sha256(draft_text.encode()).hexdigest()[:12]
    for line in WARNS:
        print("WARN", line)
    for line in dict.fromkeys(FAILS):
        print("FAIL", line)
    print(f"\n{'FAILED' if FAILS else 'PASSED'}: {len(set(FAILS))} failures, {len(WARNS)} warnings, draft sha {sha}")
    if FAILS:
        sys.exit(1)
    if not args.deliver:
        print(f"Now view every image in {work / 'shots'} and write review.json, then run with --deliver.")
        return
    problems = review_problems(work, sha)
    if args.deliver.exists() and not args.replace:
        problems.append(f"{args.deliver} already exists (use --replace only if the user agreed)")
    if problems:
        print("NOT DELIVERED:\n  " + "\n  ".join(problems))
        sys.exit(2)
    args.deliver.write_text(draft_text)
    print(f"DELIVERED {args.deliver}")


if __name__ == "__main__":
    main()
