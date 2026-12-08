# Career Intelligence Assistant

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
