# Claude Code skills

**Two skills that turn code and notes into pages you can learn from.**

| Skill | Ask for | You get |
|---|---|---|
| [code-walkthrough](code-walkthrough/) | "make a call walkthrough for this project" | a page that steps through a real run, with the calling line and the running code beside each arrow |
| [lesson-page](lesson-page/) | "make a lesson page from these notes" | a single-file lesson with demos, delivered only after it passes validation |

## Why

Reading a project file by file does not show the order things happen in, and a generated explanation can sound right while being wrong. Both skills work from what is really there: `code-walkthrough` records a real run, and `lesson-page` checks each claim, code line and number against your sources.

## Install

With Node.js installed, one command:

```bash
npx skills add manojbaliyan16/claude-code-skills -g -a claude-code
```

It lists both skills and lets you choose. Add `--skill code-walkthrough` or `--skill lesson-page` to install one. `-g` installs for all your projects; leave it out to install only in the current one.

`npx skills` is the open-source installer from [skills.sh](https://skills.sh). It copies the skill folders from this repository. The skills need Python to run, and Node.js only to install this way.

Without Node.js, copy the folders yourself:

```bash
git clone https://github.com/manojbaliyan16/claude-code-skills.git
mkdir -p ~/.claude/skills
cp -R claude-code-skills/code-walkthrough claude-code-skills/lesson-page ~/.claude/skills/
```

Start a new Claude Code session, then type `/code-walkthrough` or `/lesson-page`, or just ask in your own words.

If you already have a skill with the same name, move yours aside first, or the new one will overwrite it.

## Try it on the toy project

[examples/toy-shop](examples/toy-shop/) has two small files to try both skills on. From that folder:

```bash
python3 ../../code-walkthrough/scripts/build.py walkthrough.py
open walkthrough.html

python3 ../../lesson-page/scripts/build.py "$PWD/lesson"
python3 ../../lesson-page/scripts/validate.py "$PWD/lesson"
```

On Linux use `xdg-open` in place of `open`.

## Tests

```bash
python3 -m unittest discover -s tests
```

The lesson-page tests need Chrome or Chromium and are skipped without it.

## License

[MIT](LICENSE)
