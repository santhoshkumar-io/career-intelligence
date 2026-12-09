"""Match one resume against one job post's skills. GPT gives Yes / Partly / No + a proof line;
the code here enforces the rules. No numbers are made here: scores are core/score.py.
"""

import re
from typing import Any

from core import proof
from core.forms import ask, ask_async, wrap
from core.models import JobForm, MatchReply, SkillKind, SkillMatch

SKILLS_START = "<<<JOB_SKILLS_START>>>"
SKILLS_END = "<<<JOB_SKILLS_END>>>"
BAD_MATCH = "Couldn't match this job. Try again."


def key(skill: str) -> str:
    """Compare skills ignoring capitals and spacing."""
    return re.sub(r"\s+", " ", skill).strip().lower()


def job_skills(job: JobForm) -> list[tuple[str, SkillKind]]:
    """The skills to check, each once. A skill in both lists counts as a must-have."""
    seen: set[str] = set()
    out: list[tuple[str, SkillKind]] = []
    for kind, skills in (("must", job.must_have), ("nice", job.nice_to_have)):
        for skill in skills:
            k = key(skill)
            if k and k not in seen:
                seen.add(k)
                out.append((skill.strip(), kind))
    return out


def build_input(resume_text: str, skills: list[str]) -> str:
    """The skills list and the resume text, each in its own marked data block.
    Only the resume text goes in the document block, so every proof line must come from it."""
    listed = "\n".join(f"- {s}" for s in skills)
    return wrap(listed, SKILLS_START, SKILLS_END) + "\n\n" + wrap(resume_text)


def apply_rules(
    skills: list[tuple[str, SkillKind]], reply: MatchReply, resume_text: str
) -> list[SkillMatch]:
    """Every job skill gets exactly one result, whatever GPT returned.

    - A skill GPT left out → no. A skill GPT made up → dropped.
    - kind comes from the job form, never from GPT.
    - A yes or partly with no proof line counts as no.
    - A yes or partly whose proof line isn't really in the resume (or proves nothing, like a
      bare heading) counts as no, marked not_checked (V5, core/proof.py).
    """
    by_key = {}
    for v in reply.matches:
        by_key.setdefault(key(v.skill), v)  # the first answer for a skill wins
    out = []
    for skill, kind in skills:
        v = by_key.get(key(skill))
        if v is None or v.verdict == "no":
            out.append(SkillMatch(skill=skill, kind=kind, verdict="no"))
            continue
        quote = (v.proof or "").strip() or None
        if quote is None:
            out.append(SkillMatch(skill=skill, kind=kind, verdict="no"))
        elif not proof.check(quote, resume_text, skill):
            out.append(SkillMatch(skill=skill, kind=kind, verdict="no", not_checked=quote))
        else:
            out.append(SkillMatch(skill=skill, kind=kind, verdict=v.verdict, proof=quote))
    return out


def match_job(resume_text: str, job_form: JobForm, client: Any = None) -> list[SkillMatch]:
    """One GPT call per job post. Raises FormError with a plain message on failure."""
    skills = job_skills(job_form)
    if not skills:
        return []
    data = build_input(resume_text, [s for s, _ in skills])
    reply = ask("match", data, MatchReply, client, bad_shape=BAD_MATCH)
    return apply_rules(skills, reply, resume_text)


async def match_job_async(
    resume_text: str, job_form: JobForm, client: Any = None
) -> list[SkillMatch]:
    """`match_job` on the async client (V10). The same rules apply to the reply."""
    skills = job_skills(job_form)
    if not skills:
        return []
    data = build_input(resume_text, [s for s, _ in skills])
    reply = await ask_async("match", data, MatchReply, client, bad_shape=BAD_MATCH)
    return apply_rules(skills, reply, resume_text)
