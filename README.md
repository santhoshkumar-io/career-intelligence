# Career Intelligence Assistant

## How I got here

I started by writing down the problem I wanted to solve. Then I sketched the architecture.

My first idea was to use a vector database. But a resume and a few job posts are only a few pages, so GPT can read all of it directly. I dropped the vector database for now. I can add it later if the app needs it.

Once I'd settled that, I redrew the architecture around the final plan. Then I went through the edge cases, looking for anything that could leave a gap, and fixed the design where it needed it. After that I wrote the final build plan, using Claude Code in plan mode.

Last, I wrote the working rules for the project, set up the folder structure and the requirements file, and made my first commit.

Next I built the upload screen, with one box for the resume and one for job posts. Once I started using it, I saw it needed more checks than I'd planned, so I added them. Then I went through the edge cases one by one and made sure the right warning showed up for each.

One trade-off: when a file lands in the wrong box, the app now just removes it and says why, rather than asking the user what to do. I went with that because the checks only flag a file when they're fairly sure, so a wrong call should be rare.

Finally, I put the app in a Docker container so it runs with one command.
