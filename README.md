# Claude Code skills

**Two skills that turn code and notes into pages you can learn from.**

| Skill | Ask for | You get |
|---|---|---|
| [code-walkthrough](code-walkthrough/) | "make a call walkthrough for this project" | a page that steps through a real run, with the calling line and the running code beside each arrow |
| [lesson-page](lesson-page/) | "make a lesson page from these notes" | a single-file lesson with demos, delivered only after it passes validation |

## Why

Reading a project file by file does not show the order things happen in, and a generated explanation can sound right while being wrong. Both skills work from what is really there: `code-walkthrough` records a real run, and `lesson-page` checks each claim, code line and number against your sources.

## Install

```bash
git clone https://github.com/manojbaliyan16/claude-code-skills.git
mkdir -p ~/.claude/skills
cp -R claude-code-skills/code-walkthrough claude-code-skills/lesson-page ~/.claude/skills/
```

Start a new Claude Code session, then type `/code-walkthrough` or `/lesson-page`, or just ask in your own words.

If you already have a skill with the same name, the copy will mix with it. Move yours aside first.

## Try it on the toy project

[examples/toy-shop](examples/toy-shop/) has two small files to try both skills on. From that folder:

```bash
python3 ../../code-walkthrough/scripts/build.py walkthrough.py
open walkthrough.html

python3 ../../lesson-page/scripts/build.py "$PWD/lesson"
python3 ../../lesson-page/scripts/validate.py "$PWD/lesson"
```

On Linux use `xdg-open` in place of `open`.

## License

[MIT](LICENSE)
