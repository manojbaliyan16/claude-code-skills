---
name: code-walkthrough
description: Build an interactive step-through page showing how code runs, with one coloured lane per file, one arrow per call, Play/Prev/Next, and the calling line and running code beside it. Use whenever the user asks for a call flow, code walkthrough, "how does the flow go", "which code calls which", "which piece of code is used at each step", a page like the Receipts or call-flow page, or to reverse engineer how a Python project executes, even if they do not name this skill. Always use it instead of hand-writing such a page or using a static diagram.
---

# Code walkthrough

One page, always the same design. Only the data changes. The design lives in `assets/template.html` and the generator in `scripts/build.py`.

## Rules

- **Same page every time.** Do not edit the template or the generator for one project, and do not write another page by hand. Everything project-specific goes in the scenario file. Change the skill itself only when the user asks for the design to change.
- **Facts only.** Callers, order and code come from a real run. If something did not run, it is not on the page. Do not add explanations of your own to the page. Never guess a setting: read the code, and ask the user if the code does not answer it.
- **Do not change the user's code** to make the page. Add numbered comments only if the user asks.
- **Python only.** Calls in other languages are not traced. A browser request can be linked to its sending line with `triggers`, which the page labels as a text search. If the project is not Python, say that this skill cannot trace it.

## Steps

1. **Read the code that will run.** Find the file or module the user executes, what it writes or deletes, what network or paid calls it makes, and what input it waits for.
2. **Make the run safe.** It executes the real program. Point every data folder at `{tmp}` through `env`, and replace paid or remote calls with stand-ins inside `drive()`. If something destructive cannot be redirected, ask before running.
3. **Write the scenario file** in the project (for example `.walkthrough/scenario.py`), starting from `examples/receipts.py`. Do not put it in the skill folder.
4. **Choose numbering.** `"comments"` if the code already has `# ①` step comments, so the page matches the code. Check they exist. Otherwise `"trace"`, which numbers in the order things first run.
5. **Run it** from the project folder with the project's own Python:
   `python ~/.claude/skills/code-walkthrough/scripts/build.py .walkthrough/scenario.py`
6. **Check it.** Read the printed step list: every stage present, callers sensible, and any "no numbered comment" line reported to the user. Then screenshot a middle step in a headless browser (`file://.../page.html#12`) and look at it. Headless Chrome does not finish the smooth scroll, so the diagram may stay at the top while the code panel shows step 12.
7. **Report** the link, what the run did and did not exercise, which calls were stand-ins, and that the page is a copy of the code that must be rebuilt after edits. Do not publish it unless asked.

## CONFIG keys

| Key | Meaning |
|---|---|
| `title` | Page heading |
| `command` | What the user types, shown on the start block |
| `entry` | File that is run, relative to the project folder. With `module`, its `__main__.py` |
| `module` | For `python -m name`, the module name |
| `argv` | Arguments for the program |
| `numbering` | `"comments"` or `"trace"` |
| `out` | Where the page is written |
| `env` | Environment variables, `{tmp}` is a new temporary folder |
| `exclude` | Path parts to leave off the page |
| `include` | `file:Class` for a numbered class with no methods |
| `triggers` | `"file:function": [file, regex]` for callers Python cannot see |
| `stages` | `[title, "file:function"]`, the first with `null`. `file:__main__` is the start block |
| `you` | Name and subtitle of the first lane |
| `services` | Outside services to give their own lane, see below |
| `lanes` | `file: [subtitle, colour]`, in left to right order. Other files follow in run order |

## Outside services

A language model, database or web API has no file in the project, so it gets no lane unless it is listed in `services`. Each entry: `name`, `short` (step label prefix), `sub`, `colour`, `path` (part of the library's file path), `functions` (the library functions to watch), `returns` (those whose reply gets an arrow back) and `note` (shown with the step, for example that a stand-in answered). Always look for such services when reading the code and list them. Find `path` and `functions` in the installed library, do not guess them. Only calls that happened in the run appear, so make `drive()` reach them, for example with a follow-up question.

`drive(tmp)` is for programs that wait, such as servers: wait until ready, then use it as a user would. It runs while the program runs, and the page is built when it returns. Omit it for commands that finish by themselves.
