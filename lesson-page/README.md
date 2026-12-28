# lesson-page

**A lesson page that has to pass its checks before you see it.**

The skill turns class notes, slides, notebooks, code files or a whole codebase into one self-contained HTML page with sections, code, diagrams, try-it demos and quizzes.

![A lesson page about a small program, showing the opening and the flow](../docs/lesson-page.png)

## Why use it

Generated study pages fail in two ways: invented content, and demos that are quietly broken. Each has a check.

| Check | What fails it |
|---|---|
| Claims | a statement with no word-for-word quote from a source |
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

Delivery also needs `review.json`, with a note for every screenshot.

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
- The page loads its fonts from Google Fonts, and falls back to system fonts when offline.
- The checks confirm that quotes and code exist in your sources. They cannot confirm that every sentence means what the source means, so read the page.
- Use material you have the right to reuse.
