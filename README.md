# Career Intelligence Assistant

## Demo videos

I recorded a walkthrough of the app, split into three parts:

1. [Part 1](https://www.loom.com/share/c7b9c740170c40558678f4a17edf39c7)
2. [Part 2](https://www.loom.com/share/ad6b3ab674984bd6b8e9f1149a9db7bd)
3. [Part 3](https://www.loom.com/share/9a0ca93c82b24fabade36f00f9c6d83c)

## How to run

You need an OpenAI API key. Copy `.env.example` to `.env` and put the key after `OPENAI_API_KEY=`.

**With Docker** (one command):

```
docker compose up --build
```

Then open http://localhost:8501. If that port is taken, run `PORT=8600 docker compose up --build` and open port 8600 instead.

**Without Docker** (tested with Python 3.12):

```
python -m venv .venv
source .venv/bin/activate        # Windows (Git Bash): source .venv/Scripts/activate
                                 # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

**Try it with the sample files** in `samples/` (a made-up person):
1. Upload `sample_resume.pdf` in the resume box.
2. Upload the 3 job posts in the job posts box, in order: `job_1_backend.txt`, `job_2_data_engineer.txt`, `job_3_frontend.txt`.
3. The score cards show #1 Backend Engineer 75.0, #2 Data Engineer 51.7 and #3 Senior Frontend Developer 23.8.
4. Ask, for example: "What skills am I missing for Job #2?", "Compare all my jobs", "Tell me about my cloud work" or "Do I know Rust?".

**Tests and style check:**

```
pip install -r requirements-dev.txt
pytest
ruff check .
```

Tests that call OpenAI are skipped, with the reason shown, when there is no key in `.env`.

## How it works

One Python program. Every request goes through the front gate first, and everything a tab owns sits in memory under that tab's ID and is deleted after an hour of no use.

```mermaid
flowchart TB
    tab["User's browser tab<br/>random ID per tab"]
    subgraph app["One Python program"]
        gate["Screen + front gate (Streamlit)<br/>per IP each hour: 100 questions, 30 uploads"]
        upload["Upload steps<br/>checks, forms, matching"]
        score["Score by code<br/>60 / 20 / 20 split"]
        chat["Chat steps<br/>sorter, facts, answer"]
        session["Session data<br/>files, forms, scores, chat"]
        store["Search store (Chroma)<br/>resume parts, per tab"]
        gate --> upload --> score --> chat
        gate --> chat
        upload -.-> session
        upload -.-> store
        chat -.-> store
    end
    tab --> gate
    upload --> openai["OpenAI (3 models)<br/>30 s limit, automatic retries"]
    chat --> openai
    app --> monitor["Monitoring<br/>local JSON log + LangSmith (optional)<br/>time, tokens, cost; no resume text"]
```

**Upload:** code checks every file first (type, size, real content, word count). Then the resume form, the resume's search parts and all the job forms run at the same time, up to 7 calls at once. Each job's match starts as soon as its own form is back. Python works out the score.

**Chat:** a small, cheap model sorts the question into one of 5 types: skill gaps, experience, interview prep, compare jobs or off-topic. Plain code then gathers the facts for that type, and the main model answers from those facts only. The answer streams in word by word. When it ends, every quote is checked against the resume, and the skill lists and comparison table are filled in by code.

Measured on my machine: a full upload of 1 resume + 5 job posts takes 7 to 12 seconds. In chat, the first words show after about 3 seconds and the full answer after about 4.5. A full upload costs about $0.014 and a question about $0.0015, so a session with 10 questions is around 3 cents.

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
| **Quality** | Eyeballing answers | 23 test questions with expected answers run against the real API. The quote check counts dropped quotes on every answer, and the search test checks that the right resume part lands in the top 3. Around 330 offline tests use fake models. |
| **Observability** | Langfuse, OpenTelemetry, LangSmith's `wrap_openai` | A rotating JSON log with one line per model call and one per user action (tokens, cost, time, retries, error type), plus optional **LangSmith** traces where each action is the parent of its calls. No question, answer, resume text, email or phone number goes into either. (0005, 0012) |

## Taking it to production on AWS

Today it's one container with everything in memory, which is fine for a demo but not for real traffic. This is what I'd change:

- **Run it:** the same Docker image on **ECS Fargate** behind an **Application Load Balancer** with HTTPS (ACM certificate). Turn on sticky sessions, because Streamlit keeps a websocket open per tab.
- **Shared state, so it can scale out:** move sessions, rate limits and the per-tab form cache to **ElastiCache (Redis)** with a 1-hour expiry. Move vectors to a managed store, either **OpenSearch** or **Aurora PostgreSQL with pgvector**, keyed by session and deleted on expiry. Then any number of containers can serve any tab.
- **Autoscaling:** scale the ECS service on CPU and on the number of open connections. The model calls are I/O-bound, so a few small tasks go a long way.
- **Secrets:** keep the OpenAI and LangSmith keys in **Secrets Manager**, injected into the task at start-up. No `.env` in production.
- **Edge protection:** **AWS WAF** on the load balancer for IP rate limits and bot rules, on top of the app's own limits.
- **Logs and alerts:** ship the JSON lines to **CloudWatch Logs**, with metric filters for p95 answer time, error rate and cost per hour, and alarms on each. Add an **AWS Budgets** alert on OpenAI spend.
- **Release safely:** CI runs ruff, the offline tests and an image scan, pushes to **ECR**, and deploys with a rolling update. Run the live test questions before each model or prompt change.
- **One place for model calls:** route them through **Bedrock** or an LLM gateway, so models can be swapped and quotas managed in one place.

## What I'd do with more time

Today the app answers one question well: *how well do I fit this job?* Most people then close the tab. With more time, I'd turn it into something they come back to until they're hired. That's better for them, and it's what would make the product worth paying for.

1. **Coach people until they get the job.** Once someone picks the job they really want, the app turns their missing skills into a learning plan with small weekly goals, like "build a small Airflow pipeline this week". When they add the new work to their resume, the app re-scores it and they watch the number climb: 52, then 64, then 78. Streaks and a progress bar keep them going. The score only counts a skill when a line in the resume proves it, so adding a keyword isn't enough: they need a real project or job to point to. The plan ends when they mark "I got the job", and that's the result to measure the product by.

2. **Let people come back.** Coaching takes weeks, but today everything is wiped after an hour. So the next step is a login and a database that keeps each person's resumes, job posts, scores and progress. Resumes are personal, so they'd be encrypted, used only for that person, and deleted the moment they ask. With the data in a database instead of inside the app, I can also run more copies of the app as more people sign up.

3. **Build a real front end.** Streamlit was the fastest way to build and test the idea, but a product people use every week needs a proper web app (React or Next.js) and an API behind it (FastAPI). This is easier than it sounds, because all the logic in `core/` already runs without Streamlit, so only the screen changes. It also gives full control over the design, works better on phones, and lets the front end and the back end grow on their own.

4. **Make the score something people trust.** If people make career decisions from a number, it has to be fair. I'd cap the score when more than half the must-have skills are missing, so a pile of nice-to-haves can't make a weak fit look good. I'd also grow the test set with real, anonymised resumes and harder questions, and track answer quality over time, not just pass or fail.

5. **Turn fewer people away.** Many resumes are scanned PDFs, and today the app rejects them. Reading them with OCR means more people get an answer instead of an error.

6. **Make answers feel instant.** The first words already show after about 3 seconds, but sorting the question alone takes about 2. Sorting common questions with simple rules first, and only asking the model when the rules aren't sure, would make most answers start almost at once and cost less too.
