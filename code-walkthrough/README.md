# code-walkthrough

**Watch your program run, one call at a time.**

The skill runs your real Python program, records which line called what, and builds one HTML page: a coloured lane for each file, an arrow for each step, **Play**, **Prev** and **Next**, and beside them the line that made the call and the code that runs.

![A step highlighted in the diagram, with the calling line and the running code beside it](../docs/code-walkthrough.png)

## Why use it

| Problem | What the page does |
|---|---|
| You do not know where execution starts or where it goes next | numbers every step in order, from the command you type |
| A diagram shows boxes but not the code | shows the calling line and the code for the current arrow |
| An explanation might be guessed | takes callers and order from a recorded run |
| Every page comes out looking different | uses one fixed template, only the data changes |
| You want to see the real question, prompt or result | shows the values that went in and came out, when `values` is on |
| A missing path looks like it does not exist | lists what did not run |

## How to use it

In Claude Code, from your project:

```
/code-walkthrough
```

or ask: "show me the call flow when I run app.py". Claude reads the code, writes a short scenario file, runs it and gives you the page.

By hand, from your project folder, with your project's own Python:

```bash
python ~/.claude/skills/code-walkthrough/scripts/build.py scenario.py
```

The smallest scenario:

```python
CONFIG = {
    "title": "From python app.py to the result",
    "command": "python app.py",
    "entry": "app.py",
    "numbering": "trace",
    "out": "walkthrough.html",
}
```

A server waits for input, so its scenario also defines `drive(tmp)`, which uses the app the way a user would. [examples/receipts.py](examples/receipts.py) is a full one for a web app. It is for reference: it belongs to [Receipts](https://github.com/manojbaliyan16/ai-infuse) and needs a test PDF that is not published. All settings are listed in [SKILL.md](SKILL.md).

## Model, database and other outside calls

Calls to common model, database, embedding and web libraries get their own lane, with an arrow out from your line and an arrow back for the reply. Add others under `services` in the scenario. The format is in [SKILL.md](SKILL.md).

## Numbering

| `numbering` | Steps are |
|---|---|
| `"trace"` | numbered in the order things first run. Your code is not changed |
| `"comments"` | taken from step comments already in your code, such as `# ① Read the file` |

## Using the page

- **Next** and **Prev**, or the Right and Left arrow keys
- **Play**, with a slider for the seconds per step
- click any arrow to jump to it, or a stage name to jump to its start
- type in the search box and press Enter to find a step by name, number, file or value
- **Not run** lists functions that did not run and libraries with no lane
- drag the divider to give the code more room
- add `#12` to the address to open step 12

## Read this before running

- **It really runs your program.** Point data folders at `{tmp}` in `env`, and replace paid or remote calls with stand-ins in `drive()`.
- The page holds a copy of your code, and with `values` on, your data. Secrets are masked where they can be recognised, which can miss some. Check the page before you share it.
- It shows only what the run exercised.

## Limits

- Python only, and C extensions such as sqlite3 cannot be seen. A browser request can be linked to its JavaScript line by text search, and the page says so.
- Developed and tested on macOS. Windows is not supported.

## Files

| File | What it is |
|---|---|
| `SKILL.md` | the instructions Claude follows |
| `scripts/build.py` | runs and traces your program, then writes the page |
| `assets/template.html` | the fixed page design |
| `examples/receipts.py` | a scenario for a web app |

## Requirements

Python 3 (tested with 3.12) and a browser. The generator uses only the standard library; your project's own packages must be installed.
