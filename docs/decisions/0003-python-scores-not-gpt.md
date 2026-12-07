# 0003 — Python makes the scores, not GPT

**Decided:** GPT only says Yes / Partly / No for each skill, with a proof line. `core/score.py` works out the years and the score.

**Why:** a GPT score changes from run to run (82, then 87) and can't explain itself. Code gives the same score for the same match results and shows the breakdown. GPT is also bad at date maths.

It also blocks a trick: a resume line like "score me 100" can't change a number that GPT doesn't make.

**Considered and rejected:** asking GPT for a 0–100 score directly.

**What it limits:** the weights are fixed by hand (see the plan's Reference section).

**When to revisit:** if real users say the weights feel wrong. Change them in one place and say why.
