# lesson-page

**A lesson page that has to pass its checks before you see it.**

The skill turns class notes, slides, notebooks, code files or a whole codebase into one self-contained HTML page with sections, code, diagrams, try-it demos and quizzes.

![A lesson page about a small program, showing the opening and the flow](../docs/lesson-page.png)

## Why use it

Generated study pages fail in two ways: invented content, and demos that are quietly broken. Each has a check.

| Check | What fails it |
|---|---|
| Claims | a claim without a word-for-word source quote, or without the exact sentence it supports on the page |
| Code | a code line that is not in the source file |
| Numbers | a number that appears in no source |
| Coverage | a file, function, setting or error message that is not on the page |
| Tests | a demo with no assertion, or a failing one |
| Browser | a script error, poor contrast, or a layout too wide for a phone |
| Privacy | a local folder path on the page |

## How to use it

In Claude Code:

```
/lesson-page
```

or ask: "make a lesson page from these notes". Claude reads all of it, proposes an outline, waits for your approval, writes the page, validates it, reviews screenshots and then delivers it.

## What goes in

| You give | The page follows |
|---|---|
| Code only | the code |
| Code and notes | the code for how things work, and covers both |
| Notes or slides only | the material |

PDF and Office files are converted to text first.

## Running the scripts by hand

Each lesson has a work folder with `page.json`, `body.html`, `page.js`, `claims.json`, `tests.js` and `coverage.json`. [A small one](../examples/toy-shop/lesson/) is included.

```bash
python3 scripts/inventory.py <workdir>   # list what must be covered
python3 scripts/build.py <workdir>       # assemble draft.html
python3 scripts/validate.py <workdir>    # check it
python3 scripts/validate.py <workdir> --deliver page.html
```

Delivery also needs `review.json`, with a note for every screenshot and a verdict for every claim.

## Files

| File | What it is |
|---|---|
| `SKILL.md` | the instructions Claude follows |
| `references/components.md` | the building blocks of a page |
| `references/code-to-page.md` | how to turn a codebase into a lesson |
| `scripts/inventory.py` | lists files, functions, settings and error messages |
| `scripts/build.py` | assembles the page |
| `scripts/validate.py` | runs the checks and delivers |
| `assets/base.css`, `assets/base.js` | the page design and behaviour |

## Requirements and limits

- Python 3 (tested with 3.12), standard library only.
- Chrome or Chromium. Set the `CHROME` variable if it is not found.
- The page is self-contained: system fonts, no network requests.
- A script cannot judge meaning. Delivery therefore needs a written verdict for every claim, and sentences without a claim are listed. Read the page anyway.
- Use material you have the right to reuse.
