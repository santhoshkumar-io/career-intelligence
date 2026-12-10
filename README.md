# Career Intelligence Assistant

## Demo video

**[Watch the v2 demo on YouTube](https://youtu.be/bezEhEg_y7s)**: the React app and the API.

The earlier walkthrough of v1's screen (branch `main`, tag `v1`) is in three parts: [Part 1](https://www.loom.com/share/c7b9c740170c40558678f4a17edf39c7), [Part 2](https://www.loom.com/share/ad6b3ab674984bd6b8e9f1149a9db7bd), [Part 3](https://www.loom.com/share/9a0ca93c82b24fabade36f00f9c6d83c).

| First visit | Analysing | Scored |
|---|---|---|
| ![The first screen: three steps and "Try with sample files"](docs/screenshots/v20-empty.png) | ![Each file's stage live, and a card waiting for its match](docs/screenshots/v20-analysing.png) | ![Score cards, best first, with the breakdown](docs/screenshots/v20-scored.png) |

| Chatting | On a phone | Swagger |
|---|---|---|
| ![A streamed answer with a quote from the resume](docs/screenshots/v20-chatting.png) | ![The phone layout, with "Your fit" and "Chat" tabs](docs/screenshots/v20-phone.png) | ![The API's Swagger page](docs/screenshots/v20-swagger.png) |

## How to run

You need an OpenAI API key. Copy `.env.example` to `.env` and put the key after `OPENAI_API_KEY=`.

**With Docker** (one command):

```
docker compose up --build
```

Then open http://localhost:8080 for the app, and http://localhost:8080/api/docs for the API (Swagger). If port 8080 is taken, run `PORT=8600 docker compose up --build` and use port 8600 instead.

This starts two containers: `web` (nginx serving the React app and passing `/api/` on) and `api` (FastAPI). Only `web` is published; the key goes to `api` only.

**Without Docker** (tested with Python 3.12 and Node 26), in two terminals:

```
python -m venv .venv
source .venv/bin/activate        # Windows (Git Bash): source .venv/Scripts/activate
                                 # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn api.main:app --port 8000
```

```
cd web
npm ci
npm run dev                      # http://localhost:5173, passes /api to port 8000
```

**Try it with the sample files:** press **Try with sample files** on the first screen. It sends the files in `samples/` (a made-up person) through the normal upload: `sample_resume.pdf` and 3 job posts.
1. The score cards show Backend Engineer (Python) 75.0, Data Engineer 51.7 and Senior Frontend Developer about 24 (23.8 to 27.5 across runs: the skill matches come from GPT, so a borderline skill can flip; the score itself is code).
2. Ask, for example: "What skills am I missing for the Data Engineer job?", "Compare all my jobs", "Tell me about my cloud work" or "Do I know Rust?". **Ask about this job** on a card picks that job for the chat.

**Tests and checks:**

```
pip install -r requirements-dev.txt
pytest                           # Python: offline tests with fake models, plus live ones
ruff check .

cd web
npm run check                    # types, lint, format, unit tests, API types up to date
npm run e2e                      # Playwright + axe at 1280 and 390 px, against the API on fake models
```

Tests that call OpenAI are skipped, with the reason shown, when there is no key in `.env`. The browser tests use the installed Chrome.

## How it works

Three layers, and each talks only to the next: the React app calls the API over HTTP, the API calls `core/`, and `core/` holds all the logic (no web framework in it). Everything a browser tab owns sits in memory in the API under that tab's session id, and is deleted after an hour of no use.

```mermaid
flowchart TB
    tab["Browser tab<br/>React app, session id per tab"]
    subgraph web["web container"]
        nginx["nginx<br/>the built app, security headers<br/>/api/ passed on, streams unbuffered"]
    end
    subgraph api["api container (not published)"]
        fastapi["FastAPI (api/)<br/>sessions, one error shape, limits per IP<br/>Server-Sent Events for progress and answers"]
        subgraph core["core/ (plain Python)"]
            upload["Upload steps<br/>checks, forms, matching"]
            score["Score by code<br/>60 / 20 / 20 split"]
            chat["Chat steps<br/>sorter, facts, answer, proof check"]
            store["Search store (Chroma)<br/>resume parts, per tab, in memory"]
        end
        fastapi --> upload --> score
        fastapi --> chat
        upload -.-> store
        chat -.-> store
    end
    tab --> nginx --> fastapi
    upload --> openai["OpenAI (3 models)<br/>30 s limit, automatic retries"]
    chat --> openai
    api --> monitor["Monitoring<br/>JSON log (volume) + LangSmith (optional)<br/>time, tokens, cost; no resume text"]
```

**Upload:** code checks every file first (type, size, real content, word count). Then the resume form, the resume's search parts and all the job forms run at the same time, up to 7 calls at once. Each job's match starts as soon as its own form is back. Python works out the score.

**Chat:** a small, cheap model sorts the question into one of 5 types: skill gaps, experience, interview prep, compare jobs or off-topic. Plain code then gathers the facts for that type, and the main model answers from those facts only. The answer streams in word by word. When it ends, every quote is checked against the resume, and the skill lists and comparison table are filled in by code.

Measured on my machine, through the Docker containers (V20): a full upload of 1 resume + 5 job posts takes 7.0 to 7.8 seconds, and the first score card shows after about 5. In chat, over 20 test questions, the first words show after 3.0 seconds (median; 95% within 3.3) and the full answer after 4.3 (95% within 5.4). A full upload costs about $0.014 and a question about $0.0015, so a session with 10 questions is around 3 cents.

## The API

FastAPI, documented at **`/api/docs`** (Swagger, with "Try it out") and `/api/redoc`. The schema is also in [`docs/openapi.json`](docs/openapi.json), and a test fails if it is out of date.

- **Sessions.** `POST /api/v1/sessions` returns an id; every other call sends it in the `X-Session-ID` header. One session per browser tab, cleared after 1 hour without a call (then `410 session_expired`). Only one change runs per session at a time; a second one gets `409 busy`.
- **Endpoints:** state (`GET /state`), files (upload, retry, remove, view the text read), the questions the app sometimes asks ("Is this your resume?", "Replace your resume?"), jobs (remove, match again) and chat (`GET`/`POST /chat/messages`). Every change returns the whole state, so the screen never has to guess.
- **One error shape** for every non-2xx reply: `{"error": {"code", "message", "retry_after_seconds", "request_id"}}`. `message` is plain text that can go straight on screen. Every reply has an `X-Request-ID` header, and the same id is in the log lines.
- **Streaming.** `POST /files` and `POST /chat/messages` stream Server-Sent Events when asked with `Accept: text/event-stream`: `progress` for each file's stage, `scored` as each job's card is ready, then `done` with the final state; for questions, `delta` pieces of text, then `done` with the checked answer. Without that header they return one JSON reply.
- **Limits:** 30 file uploads and 100 questions per hour per address, `429` with `Retry-After`. Files up to 5 MB each, 32 MB per request.

## The frontend

React 19 and TypeScript (strict), built with Vite, in `web/`.

- **Structure:** one folder per feature in `web/src/features/` (`upload`, `fit`, `files`, `chat`, `session`, `start`, `layout`, `state`), each with its components and hooks. Small UI parts in `src/components/ui/` are built on Radix (shadcn/ui style) and styled with Tailwind.
- **State:** the server's state is the truth. TanStack Query holds it; every change replaces it with the state the API returns. Live progress and streamed answers are kept apart until their `done` replaces them, so nothing jumps or shows twice.
- **API types are generated** from `docs/openapi.json` (`npm run gen:api`), never written by hand. One small client adds the session header, reads the error shape and reads Server-Sent Events from a `fetch` POST.
- **UX choices** (more in [`docs/ux-notes.md`](docs/ux-notes.md)): a first screen with 3 steps and sample files; work shown as it happens (each file's stage, each card as it's scored, answers word by word); asking before anything that loses work; plain words (no "session", "token" or "API" on screen); and below 1024 px, "Your fit" and "Chat" tabs with a "new" badge.
- **Accessibility:** keyboard-only use works end to end, dialogs trap and give back focus, one polite announcement when an answer finishes, scores have text equivalents, and colour is never the only signal. axe finds no issues, and Lighthouse accessibility scores 100.
- **Safety:** file text is shown as text. `dangerouslySetInnerHTML` is banned by a lint rule, and Markdown is shown with raw HTML off. nginx sends a Content-Security-Policy allowing only same-origin scripts and connections.

**Why React with an API, rather than keeping v1's screen.** v1's screen and its logic ran in the same Python process, so the only way to use the app was that one screen. Putting an HTTP API in front of `core/` means anything can use it: the React app, Swagger, a test, or another product later. React then let me build the screen from small parts I can test one by one, and show work as it happens: each file's stage, each card as it's scored, each answer word by word. The reviewers' feedback changed how I thought about the screen. In v1 I started from the features and placed them on the page. In v2 I started from the journey, from arriving with nothing to asking a good question, and asked what the user needs to see at each step, what can go wrong there, and how to keep their work when it does.

## How I got here

I started by writing down the problem I wanted to solve. Then I sketched the architecture.

My first idea was to use a vector database. But a resume and a few job posts are only a few pages, so GPT can read all of it directly. I dropped the vector database for now. I can add it later if the app needs it.

Once I'd settled that, I redrew the architecture around the final plan. Then I went through the edge cases, looking for anything that could leave a gap, and fixed the design where it needed it. After that I wrote the final build plan, using Claude Code in plan mode.

Last, I wrote the working rules for the project, set up the folder structure and the requirements file, and made my first commit.
## Adding upload pdf and read pdf
Next I built the upload screen, with one box for the resume and one for job posts. Once I started using it, I saw it needed more checks than I'd planned, so I added them. Then I went through the edge cases one by one and made sure the right warning showed up for each.

One trade-off: when a file lands in the wrong box, the app now just removes it and says why, rather than asking the user what to do. I went with that because the checks only flag a file when they're fairly sure, so a wrong call should be rare.

Finally, I put the app in a Docker container so it runs with one command.

## Filling in the forms

Next I connected the OpenAI API. GPT now reads each uploaded file and fills in a fixed form, and the app shows that form on screen instead of raw text. Pydantic checks every reply, so a badly shaped answer gets one retry and then a clear error rather than a crash. I then tested the cases one by one, including a recipe uploaded as a resume and a resume that tries to slip in a fake skill.

## Matching and scoring

Then I added matching. GPT checks each skill a job post asks for and marks it as yes, partly or no, quoting a line from the resume as proof. Plain Python works out the score from those answers, so GPT never makes up a number. Each job post gets a score out of 100, and the app shows where it comes from and which skills are missing.

## Chatting about the jobs

Next I added a chat, so the user can ask about their fit, skill gaps, experience or interview prep, either for one job post or for all of them. For each question, the app picks only the facts it needs from what it has already saved: the forms, the match results and the scores. GPT answers from those facts alone and replies in a fixed form, with proof lines from the resume. The lists of missing skills and the table comparing the jobs are built in plain Python, so they always match the score cards.

## Checking the answers and logging

Then I added checks, so madeup answers get caught. Every proof line GPT gives has to really appear in the resume, and it has to prove something: a bare heading like "SKILLS" doesn't count. If a proof line fails, the claim is dropped and marked "not checked", so the score goes down and the user can see why. Every question also writes one log line with the time, the question type, tokens, cost, time taken and any errors. The log never holds the question, the answer or anything from the resume. Last, I wrote a set of 18 test questions with expected answers, and they all pass.

## Adding vector search

Then I changed the plan. I'd left the vector database out at the start, but I wanted the finished app to show it working, so I built it before the hand-in. The app now cuts the resume into labelled pieces, one per job, project and section, turns them into vectors with OpenAI's small embedding model, and keeps them in Chroma, in memory only, so nothing from the resume is saved to disk. For questions about experience or interview prep, GPT now gets the 3 pieces that best match the question instead of the whole resume. If the search can't run, the app falls back to sending the whole resume, as before. Proof lines are still checked against the full resume.

To test the search, I added 5 open questions, such as "Tell me about my cloud work", each with the piece that should come back. The right piece was in the top 3 for 4 of the 5. The one miss was still answered correctly, because the resume form is always sent too. All the earlier tests still pass.


## Version 2: an API and a React screen

Reviewers liked the error handling in v1 and asked for three things: a real HTTP API with Swagger docs, a screen built from components, and a design around the user's journey. v1 stays on `main` (tag `v1`); v2 is on branch `v2`.

Built in this order, one version at a time (notes in `docs/notes/v14.md` to `v20.md`):
1. **The API base:** sessions per tab, one error shape, request ids, health, Swagger.
2. **Files and scores over HTTP:** every upload flow from v1, with live progress streamed.
3. **Chat over HTTP:** answers streamed word by word, still proof-checked at the end.
4. **The React app:** upload and score cards first, then the chat.
5. **A UX and accessibility pass:** first run, sample files, phone layout, keyboard, every edge state, and browser tests.
6. **Two containers, and v1's screen removed.**

`core/` barely changed: an optional progress callback and a request id were added, and that's all. The API is a thin layer over it.

**What I learned.** Keeping `core/` free of any web framework from day one paid off: swapping the whole screen changed only a progress callback and a request id in it. Streaming was the hardest part. The model call has to run start to finish in one worker thread, or the cost meter and the trace lose track of it between pieces. Generating the frontend's API types from the OpenAPI file meant a changed endpoint showed up as a type error, not a bug in the browser. Browser tests with axe caught a real problem the unit tests missed: focus was lost when a dialog closed.

**What I'd do differently.** I'd design the API and the user's journey before building v1's screen, rather than retrofitting both. I'd also keep the full output of every test run, because one run during V19 failed once and I kept too little to tell why.

## RAG / LLM approach and decisions

The one rule I kept throughout: **GPT reads and explains, Python counts.** No score, year count or total on screen comes from the model. Each choice below has a short decision record in `docs/decisions/`.

| Area | What I considered | What I picked, and why |
|---|---|---|
| **LLM** | gpt-4.1-mini and gpt-4o-mini, a bigger model, a local Llama, Claude or Gemini | **gpt-5.4-mini**, pinned to a dated version, for forms, matching and answers. **gpt-6-luna**, with reasoning off, to sort questions, because that reply is only a type and a job name. The two older minis shut down in January 2027. A local model was slower and weaker at filling fixed forms. (0004, 0007) |
| **Embeddings** | OpenAI small vs large | **text-embedding-3-small.** Resume pieces are short and clear, so the large model adds cost for very little gain. |
| **Vector database** | None at all (a resume fits in the prompt), FAISS, Pinecone or Qdrant, Chroma on disk | **Chroma, in memory, one collection per tab.** Easy label filtering, nothing written to disk, gone when the tab expires. Hosted databases are far too much for a few pages. (0001, 0006) |
| **Orchestration** | LangChain, LlamaIndex, LangGraph, an agent loop | **Plain Python, a fixed pipeline:** sort, gather facts, answer, check. It's about four steps, so a framework would hide more than it helps, and the prompts stay easy to read. An agent loop only pays off with many tools. (0002) |
| **Prompt and context** | Sending everything every time | One prompt file per step in `prompts/`. Fixed instructions go first so prompt caching works, and the changing data goes last. Uploaded text always sits between start and end markers. Chat sends only the facts for that question type: the top 3 resume parts, the saved match results and the code-built score table, plus the last 6 messages. |
| **Guardrails** | Trusting the model's own judgement | Uploaded text is treated as data, never instructions, and copies of the markers are stripped out. Files are checked by code before any model call. Every reply must fit a Pydantic schema. Every quote must really be in the resume, or it's dropped. Off-topic questions get a fixed reply. Answers are shown as Markdown with HTML off. There are rate limits per IP. |
| **Quality** | Eyeballing answers | 23 test questions with expected answers run against the real API. The quote check counts dropped quotes on every answer, and the search test checks that the right resume part lands in the top 3. About 370 offline Python tests use fake models; the React app has 60 unit tests and Playwright runs (with axe) against the real API on fake models. |
| **Observability** | Langfuse, OpenTelemetry, LangSmith's `wrap_openai` | A rotating JSON log with one line per model call and one per user action (tokens, cost, time, retries, error type), plus optional **LangSmith** traces where each action is the parent of its calls. No question, answer, resume text, email or phone number goes into either. (0005, 0012) |

## Taking it to production on AWS

Today it's two containers on one machine with everything in memory, which is fine for a demo but not for real traffic. This is what I'd change:

- **The screen:** the built React app is plain static files, so it goes to **S3** behind **CloudFront** (HTTPS with an ACM certificate, the same security headers as nginx sets today, cached at the edge). `/api/*` on the same CloudFront domain is passed to the API, so the browser still sees one origin and no CORS is needed.
- **The API:** the same Docker image on **ECS Fargate** behind an **Application Load Balancer**. Answers and upload progress are Server-Sent Events over plain HTTP, so there are no websockets and no sticky sessions once the state is shared. The load balancer's idle timeout must be longer than the slowest upload.
- **Shared state, so it can scale out:** move sessions, rate limits and the per-tab form cache to **ElastiCache (Redis)** with a 1-hour expiry. Move vectors to a managed store, either **OpenSearch** or **Aurora PostgreSQL with pgvector**, keyed by session and deleted on expiry. Then any number of API containers can serve any tab, and the "one worker" rule goes away.
- **Autoscaling:** scale the ECS service on CPU and on the number of open requests. The model calls are I/O-bound, so a few small tasks go a long way.
- **Secrets:** keep the OpenAI and LangSmith keys in **Secrets Manager**, injected into the API task at start-up. No `.env` in production, and nothing secret in the static files.
- **Edge protection:** **AWS WAF** on CloudFront for IP rate limits and bot rules, on top of the API's own limits.
- **Logs and alerts:** ship the JSON lines to **CloudWatch Logs**, with metric filters for p95 answer time, error rate and cost per hour, and alarms on each. Add an **AWS Budgets** alert on OpenAI spend.
- **Release safely:** CI runs ruff, the offline tests, `npm run check`, Playwright and an image scan, then pushes the API image to **ECR** and the static files to S3, and deploys with a rolling update. Run the live test questions before each model or prompt change.
- **One place for model calls:** route them through **Bedrock** or an LLM gateway, so models can be swapped and quotas managed in one place.

## What I'd do with more time

Today the app answers one question well: *how well do I fit this job?* Most people then close the tab. With more time, I'd turn it into something they come back to until they're hired. That's better for them, and it's what would make the product worth paying for.

1. **Coach people until they get the job.** Once someone picks the job they really want, the app turns their missing skills into a learning plan with small weekly goals, like "build a small Airflow pipeline this week". When they add the new work to their resume, the app re-scores it and they watch the number climb: 52, then 64, then 78. Streaks and a progress bar keep them going. The score only counts a skill when a line in the resume proves it, so adding a keyword isn't enough: they need a real project or job to point to. The plan ends when they mark "I got the job", and that's the result to measure the product by.

2. **Let people come back.** Coaching takes weeks, but today everything is wiped after an hour. So the next step is a login and a database that keeps each person's resumes, job posts, scores and progress. Resumes are personal, so they'd be encrypted, used only for that person, and deleted the moment they ask. With the data in a database instead of inside the app, I can also run more copies of the app as more people sign up.

3. **Build a real front end.** Done in v2: a React app and a FastAPI layer in front of `core/` (see "The frontend" and "The API" above). Next on the screen: a side-by-side view of two jobs, a way to save or share an answer, and splitting the chat's Markdown code out of the first download so the app loads faster on a phone.

4. **Make the score something people trust.** If people make career decisions from a number, it has to be fair. I'd cap the score when more than half the must-have skills are missing, so a pile of nice-to-haves can't make a weak fit look good. I'd also grow the test set with real, anonymised resumes and harder questions, and track answer quality over time, not just pass or fail.

5. **Turn fewer people away.** Many resumes are scanned PDFs, and today the app rejects them. Reading them with OCR means more people get an answer instead of an error.

6. **Make answers feel instant.** The first words already show after about 3 seconds, but sorting the question alone takes about 2. Sorting common questions with simple rules first, and only asking the model when the rules aren't sure, would make most answers start almost at once and cost less too.
