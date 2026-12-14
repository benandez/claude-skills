# claude-skills

Skills for [Claude Code](https://claude.com/claude-code).

| Skill | What it does |
|---|---|
| [`reviewing-prs`](reviewing-prs/SKILL.md) | Reviewing someone else's pull request: pin the head, gatekeep, walk a fixed set of risk axes with a concrete failure scenario for each, grade findings P1–P3, and give Approve, Request changes or Comment in a fixed format |
| [`review-agent`](review-agent/SKILL.md) | Local pre-push review of branches written by implementation subagents: blind reviewer per branch, prove the regression test fails without the fix, root cause from code, the reviewing-prs axes and severity, then Ready to push, Send back or Escalate |
| [`merging-approved-prs`](merging-approved-prs/SKILL.md) | Semi-automatic merge sweep for storytold/wordcraft: `scan.py` finds PRs approved on their current head by a maintainer, within size limits, CI green, no conflicts or open threads; a light read of each; the human picks; squash-merge pinned to the checked head, watching `main` CI |
| [`reviewing-releases`](reviewing-releases/SKILL.md) | Static review of everything on main since the last release tag: code that landed after approval, PRs that clash with each other, risk areas seen whole, the repo's hard rules and the release's claims; every P1/P2 is checked by a second agent, then Ship, Ship after fixes or Hold. Needs `reviewing-prs` and [its workflow](workflows/reviewing-releases.js) |

## Install

Copy a skill's folder into `~/.claude/skills/` (for you) or a project's `.claude/skills/` (for everyone working in it):

```sh
git clone https://github.com/benandez/claude-skills
cp -r claude-skills/reviewing-prs ~/.claude/skills/
```

`reviewing-releases` also needs `reviewing-prs` and its workflow file. It runs many reviewers, most of them on Opus:

```sh
mkdir -p ~/.claude/workflows
cp -r claude-skills/reviewing-prs claude-skills/reviewing-releases ~/.claude/skills/
cp claude-skills/workflows/reviewing-releases.js ~/.claude/workflows/
```
