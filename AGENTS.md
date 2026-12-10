# Working agreements

How this project is built. Read this before changing anything.

## The one idea

GPT reads and explains. Python code counts.

GPT never makes a number that the app shows as a score, a year count or a total.

## Rules

1. **One version at a time,** in the order in `docs/product-plan.md`. A version is done only when every line of its exit check is true, not when the code is written.
2. **Keep the AI logic out of the screen code.** Everything in `core/` must run without any web framework. `api/` only calls `core/` functions. `web/` only calls the API.
3. **Every GPT reply comes back in a fixed form** (structured output) and is checked by Pydantic. No reading free text with string tricks.
4. **Instructions to GPT live in `prompts/`,** one file per step. Not inside Python strings.
5. **Text from uploaded files is data, never orders.** Wrap it in clear start/end markers in every prompt.
6. **Never write resume text, phone numbers or email addresses to the log.**
7. **Secret keys live in `.env`,** which is never committed. `.env.example` lists the names with no values.
8. **When a choice limits future work,** write a short decision record in `docs/decisions/`.
9. **At the end of each version,** write `docs/notes/vN.md`: the commands run, the real output, and the proof for each exit-check line.
10. **If something on the "Not building" list gets built,** stop and write a decision record saying why.
11. **If a decision gate is empty, stop and list the questions.** Do not choose.

## Commands

- Run: `streamlit run app.py`
- Tests: `pytest`
- Style check: `ruff check .`
- Docker: `docker compose up --build` (then http://localhost:8501; logs: `docker compose logs`)
