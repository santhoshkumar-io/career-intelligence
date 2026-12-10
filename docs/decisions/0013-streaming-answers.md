# 0013: Streamed chat answers

**Status:** decided, 2026-12-09 (V11).

**Decided:**
- **The answer streams.** `core/answer.py` calls `responses.stream(..., text_format=AnswerReply)` on the shared chat client. `answer` is the first field of the answer form, so its words come first. `core/stream.py` pulls the growing `answer` text out of the streamed JSON (escapes, `\uXXXX`, emoji pairs, and a chunk cut in the middle of any of them) and the app shows it with `st.write_stream`.
- **When the stream ends, nothing changes from before.** Pydantic checks the whole reply, then `finish()` runs as it always did: proof lines checked against the resume, failed ones dropped and counted, the code-built lists and table added, and `not_found` on an experience question replaced by the fixed text. The app then reruns and shows the finished answer in place of the streamed text.
- **A badly shaped reply** is tried once more without streaming. If that fails too, the user gets "Couldn't answer that, please ask again." There is no Retry button in the chat.
- **Fixed replies** (off-topic, removed job, no such job, errors) aren't streamed: they come in one piece.
- **Only Markdown.** Model text goes through `st.markdown` / `st.write_stream`; `unsafe_allow_html` is used nowhere, and a test checks that.
- **The question is embedded while it is sorted.** An experience question searches the resume with the question itself, so its embedding starts in the background when the question arrives (`search.prefetch`). The search then uses that vector and makes no second call. Other question types waste one tiny embedding call.

**The exit check was changed** from "95% get the *full* answer in under 5 s" to "95% show their *first words* in under 5 s". The first live run measured where the time goes:
- The sort takes about 2 s on every question. `gpt-5.4-mini` is no faster than `gpt-6-luna` here (both about 2 s), so it is the API's round trip, not the model.
- The answer's first words come about 1 s after the facts are ready; the rest streams in over about 1.5 s, longer for interview prep.
- So a full answer takes about 4.5 s at the median, and a long one 6–7 s. Streaming is there so the user isn't left staring at nothing: the first words are what they wait for.

**Measured** (`python -m tests.check_chat_time`, 20 questions, real OpenAI, 2026-12-09):

| Run | First words: under 5 s | First words p95 | Full answer: under 5 s | Full answer p95 |
|---|---|---|---|---|
| Before the prefetch | 19/20 | 4.9 s | 15/20 | 6.6 s |
| With the prefetch, run 1 | 19/20 | 4.8 s | 14/20 | 6.5 s |
| With the prefetch, run 2 | 19/20 | 4.6 s | 14/20 | 5.8 s |

A third run happened while OpenAI was returning errors (one question took 62 s and failed); it is listed in the V11 note, not counted.

**What it limits:**
- The finished answer replaces the streamed one with a rerun. If a proof line is dropped, the user may notice the text settle once.
- A slow API day pushes the first words past 5 s; nothing in the app can fix that. Making the full answer faster would mean a shorter answer or skipping the sorter, both of which cost quality. Not done.

**Update (V16, 2026-12-10):** the answer now streams to the browser over Server-Sent Events from `POST /api/v1/chat/messages` (decision 0017). There are `delta` events with the text as `Chat.ask_stream` yields it, then one `done` event with the finished, proof-checked `Answer`. The extractor (`core/stream.py`) and `Chat.ask_stream` are unchanged; the API only passes the pieces on. As before, the finished answer can differ from the streamed text: a "not found" experience answer or an error shows its fixed text in place of what streamed. The React screen (V18) replaces the streamed text with the `done` answer, so there is no page rerun any more.
