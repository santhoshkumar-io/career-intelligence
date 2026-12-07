# 0002 — A fixed pipeline, not an agent loop

**Decided:** The code sets the order of the steps. GPT never chooses what to do next. Each step is one GPT call or plain Python.

The only loops are "for each job post" and "retry once if the form is wrong".

**Why:** the same path every time, cheaper, easy to test, and easy to explain to a reviewer.

**Considered and rejected:**
- An agent loop (GPT picks tools until it's done): only pays off with many tools, like web search for salaries.
- LangChain / LlamaIndex / LangGraph: the flow is about 4 steps, so plain Python is easier to read and keeps the GPT instructions visible.

**What it limits:** adding new kinds of questions means adding a type to the "sort the question" step by hand.

**When to revisit:** if the app needs outside tools (web search, job boards).
