# Turning a codebase into a lesson page

The reader should finish able to use the project, explain each idea in it, and find the
code for each. Read all the code before outlining. Run it when that needs no keys, money or
network; ask otherwise. What was not run, say so in the footer.

## Block order

Drop a block only when the project has nothing for it.

1. What problem it solves, what the reader knows already, and a plan table.
2. Using it: every button, command, flag or endpoint, what the user sees and what runs.
3. One picture of the whole flow, and its phases (setup time, request time).
4. One block per concept, in the order data flows. Each has: a one-line definition, why it
   is needed, an everyday example labelled as one, the real code, a try-it demo, the
   settings and why those values, where it goes wrong, and the alternatives the code names.
5. Follow one real request call by call, with the actual data at each step.
6. File map: every file and function, one line each on why it exists.
7. Errors and limits: every message, its cause and the fix. Settings table. How to run it.
8. What is tested or measured, what is not, and what comes next if the code or docs say so.
9. Recap and quiz.

## Demos

Use real output: import the project's functions in a script inside the work folder, save the
results as JSON, and record the script in `page.json` `generated`. Show the case that works
and one that fails. When a demo simplifies or is scripted, the page says so. A demo that only
plays back text teaches little; prefer one where changing an input changes the result.

## Inventing nothing

Code says what happens, rarely why. Take the why from comments, docstrings, commit messages
and docs. If none says, describe the behaviour and do not guess the intention. General
background about a named technique is allowed when checked against its documentation and
marked "Added, not from the code".
