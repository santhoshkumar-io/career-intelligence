# 0009: Rate limits per network address

**Status:** decided, 2026-12-09 (V9).

**Decided:**
- **100 chat questions and 30 file uploads per network address per hour.** It is a sliding window, kept in memory in `core/limits.py`, and thread-safe. The numbers are constants in that one file.
- **The address** comes from `st.context.ip_address`. Anything that isn't a real address (`None` on localhost) counts as `"local"`.
- **Checked before any work:**
  - A question over the limit makes no model call, and the reply says when to try again: "You've reached 100 questions this hour. Try again in 12 minutes." The wait is worked out from the window.
  - A batch of files that would go over the limit is refused unread, and none of it counts.
- **Every file offered counts,** including ones the app rejects (wrong type, too long, a copy, the wrong box). Rejecting still costs work, and this stops someone probing the checks for free.
- **A file that failed on our side doesn't count.** OpenAI unreachable, a timeout after retries, a server error, or a refused key gives the slot back. `FormError.ours` marks these, and `Uploads.our_failures` counts them for the screen to refund. A badly shaped reply is not "ours": the slot is used.
- **The question isn't lost.** `st.chat_input` can't be refilled (it has no `value`, and setting its state makes it submit again). So a refused question is shown just above the box, in a block with a copy button.

**Why:**
- Each question and upload costs real money on the owner's OpenAI key. With no login, the address is the only handle there is.
- 100 questions an hour is far more than one person asks. 30 uploads is 5 full sets of 1 resume + 5 job posts.

**What it limits:**
- **Shared Wi-Fi shares the limit.** People behind one office or campus address count as one.
- **In memory:** the limits reset when the app restarts, and several app copies each keep their own count. Production needs a shared store such as Redis (see the README).
- **Behind a proxy,** the address may be the proxy's unless it passes the client's address on.

**Considered:**
- **Per session instead of per address:** a refresh would reset it.
- **Counting only accepted files:** free probing of the checks.
- **A token-bucket library:** a sliding window of timestamps is about 40 lines and easy to test.

**Update (V15, 2026-12-10):** the limits now apply through the API, with the same rules: every file offered takes a slot before any work; the whole batch is refunded when it's refused (too many job posts); files that failed on our side are refunded after the run; a refusal is 429 `rate_limited` with a `Retry-After` header and the same message. The address is the connection's (`request.client.host`). Behind nginx (V20), uvicorn's `--proxy-headers` reads `X-Forwarded-For`, trusted **only** from the proxy's address (`--forwarded-allow-ips`), never from any client. In development, Vite's proxy connects from 127.0.0.1, so everyone shares one key there.
