# 0011: Job names instead of upload-order numbers

**Status:** decided, 2026-12-09 (V9). Replaces the "Jobs are numbered in upload order" rule (V4).

**The problem:** jobs were "#1, #2, …" by upload order. Removing #1 made the old #2 the new #1. Old chat answers ("Job #2 is your best fit") then pointed at the wrong job, and a follow-up "and for job 2?" asked about a different post.

**Decided:**
- **Each job keeps its file-hash id for good.** Code finds jobs by id only.
- **It is shown by a fixed label:** `"{title} at {company}"`; the title alone if there's no company; the file name if there's no title.
- **Two jobs with the same label** get `" (2)"`, `" (3)"` in upload order: the first free suffix when the job is kept.
- **A label never changes while its job exists.** It is set once, in `Uploads._add_job`.
- **The job picker** lists labels, plus "Compare all".
- **The sorter returns a label:** `QuestionSort.job_label: str | None`, structured output.
  - It gets the current jobs, numbered in upload order (so "Job #2" still works), and the removed ones. Both lists are inside data markers: labels come from uploaded files.
  - Code maps the label to the job id, ignoring capitals and spacing.
- **Removed jobs are remembered for the session** (id + label). A question about one gets a fixed reply: "That job post (Backend Engineer at Acme) was removed, so I can't answer about it."
  - If the question contains a removed label (and no current one), code catches it before the sorter, with **no model call at all**.
  - Looser wording ("the Acme backend role") is caught from the sorter's label, with no answer call.
- **A job that never existed** gets the fixed reply `There's no job post called "X". You have N job posts.`, with no answer call.
- **When jobs were removed,** the history sent to both models starts with "These job posts were removed; do not use them: …".
- **Chat when files change:**
  - A new resume clears it.
  - Adding a job keeps it.
  - Removing one keeps it, with a small note: "Backend Engineer at Acme was removed."
- **The log** holds the first 12 characters of the job's file hash (`job_id`), never its label. A label can be a file name, and file names never go in the log (rule 6).

**What it limits:**
- **Labels can be long,** and two posts for the same role read alike apart from " (2)".
- **"Job #2" still means the 2nd job in the current list.** After a removal that's a different post than before. The cards no longer show numbers, so this only matters for people who type numbers out of habit.

**Considered:**
- **Keeping numbers but never reusing them** (#1 removed → #2 stays #2): gaps ("#2, #3, #5") look like bugs and still mean nothing to the reader.
- **Letting the sorter return a job id:** ids are long hashes, and models copy them badly. Labels are what people type.
