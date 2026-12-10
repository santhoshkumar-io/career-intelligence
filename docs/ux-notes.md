# UX notes

One page on how the screen is laid out and why. Facts about the app as built, and my reasoning behind them.

## Who and what for

A job seeker with one resume and a few job posts wants to know two things:
1. how well they fit each job, and why;
2. what to do about it (gaps, examples to talk about, interview prep).

No login. Files stay for 1 hour of inactivity in one browser tab. A refresh keeps them; closing the tab or "Start over" clears them.

I picture someone in the middle of a job search, with a handful of saved job posts open in other tabs, deciding which ones are worth applying to this week and what to say in the interview. They want a straight answer in a few minutes, with no account to create, and they want to see why the app says what it says before they trust it.

## The journey

1. **Arrive.** The screen says what it does in one line and shows the 3 steps: add your resume → add job posts → ask. "Try with sample files" runs the whole flow with the files in `samples/`, so a first-time visitor sees a result without their own resume.
2. **Add files.** Two drop zones (resume; job posts), each also a button that opens the file picker. Chosen files are listed with a check in the browser (type, size, count) before anything is sent. One **Analyse** button sends them all.
3. **Watch it work.** Each file's row shows its stage live: Checking → Reading → Matching → Done. A score card appears for each job as soon as that job is matched, so the first result is on screen in seconds, not after the slowest file.
4. **Answer questions only when needed.** If the word check and GPT disagree about a file, or a second resume arrives, a dialog asks. It can be put off (Escape) and reopened from a "Waiting for your answer" line.
5. **Read the fit.** Cards are sorted best first. Each shows the total out of 100, its three parts (must-have /60, nice-to-have /20, years /20 with "you: N, M needed"), the missing and partly-there skills, and the proof quoted from the resume (on demand).
6. **Ask.** The chat sits beside the cards (on a phone, in its own tab). Starter questions use the files' own names. "Ask about this job" on a card picks that job and moves to the question box. Answers stream in, then gain their quotes, lists or table.
7. **Change things.** View what was read from each file; remove a file (asks first); replace the resume (asks first, then the chat starts fresh); Start over (asks first).

## Layout

- **Wide screens (1024 px and up):** two panels. Left: files, then the fit cards. Right: the chat, sticky, with its own scroll. The question box stays in view while reading cards.
- **Narrow screens (below 1024 px, from 360 px):** two tabs, "Your fit" and "Chat". A "new" badge shows on the other tab when a card or an answer arrives there. Both tabs stay loaded, so switching never loses a half-typed question or a streaming answer. Below 640 px, the View and Remove buttons beside each file show only their icons (their full names stay for screen readers), so the file names have room.
- **Header:** the app name, what's left this hour in plain words ("26 of 30 files and 94 of 100 questions left this hour"), and Start over.

The chat sits beside the cards because the questions are about the cards. A user reads a score, sees a missing skill, and asks about it. With the chat below the cards, they would scroll away from the number they're asking about, and back again to check the answer against it. Side by side, the score and the answer are on screen together, and "Ask about this job" only has to move focus, not the page.

## Main choices

- **Show work as it happens.** An upload of 1 resume and 5 jobs takes 7–12 s with real models. Live stages and early cards make that wait readable. Streaming answers do the same for the chat.
- **The server's state is the truth.** Every change returns the whole state, so the screen never guesses. Early cards are replaced by the final state when the upload ends.
- **Ask before anything that loses work:** removing a file, replacing the resume, starting over. Nothing else asks.
- **Numbers come from code, and the screen says so.** Scores have text equivalents ("Fit score 72.0 out of 100"). Missing vs partly-there differ by icon and label, not only colour. Proof is quoted, and removed proof lines are counted on screen.
- **Plain words.** No "session", "token", "API" or "embedding" on screen. Messages say what happened and what to do next, in the same voice as v1's.
- **Errors keep the user's work.** A refused upload keeps the chosen files; a failed or refused question goes back in the box. The hourly limit shows a live countdown.
- **Accessible by default:**
  - Radix dialogs trap focus, return it on close and close on Escape;
  - every control has a label, and focus rings show;
  - one polite "Answer ready." when an answer finishes, not every word;
  - `prefers-reduced-motion` turns off animation;
  - AA contrast.

**Tried and dropped.** Full "View" and "Remove" labels on every file on a phone: at 360 px they squeezed the file names until they were unreadable, so below 640 px they became icons, with the names kept for screen readers. Letting a closed dialog put focus wherever the browser chose: keyboard users lost their place, so focus now goes back to the button that opened it.

**What I'd test with real users first:**
1. whether people understand the score's three parts without help, and trust it more once they see the proof;
2. whether they find "Try with sample files" and "Ask about this job" on their own;
3. whether waiting about 7 seconds feels fine when they can watch each file's stage, or still feels slow;
4. on a phone, whether the "new" badge is enough to send them to the other tab.
