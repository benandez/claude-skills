---
name: reviewing-releases
description: "Review everything that landed on main since the last release tag (or a given point): drift, seams between PRs, hotspots, sweeps, claims. Advisory, static."
disable-model-invocation: true
---

# Reviewing releases

Every PR on main was reviewed alone. This review looks for what that leaves out: code that landed after its approval (**drift**), PRs that are each right but wrong together (**seams**), and risk areas seen whole instead of a PR at a time (**hotspots**). The verdict is **advisory**: it says Ship / Ship after fixes / Hold and lists findings; the owner decides.

**Static only.** Read code at the pinned sha; CI at that sha is the build and test evidence. Run no build, test or fuzz.

The axes, severity rule, verification and red flags are those of reviewing-prs: read `~/.claude/skills/reviewing-prs/SKILL.md` before step 1 and hand its path to every reviewer you spawn. This skill only says what to point them at.

## Arguments
`[from] [to]`: `from` defaults to the newest release tag reachable from `origin/main`, `to` to `origin/main`. To review only what landed since an earlier release review, pass that review's pinned `to` sha as `from`.

## Workspace
Everything goes in `<scratchpad>/release-review/<from>..<to-short>/`: `inventory.tsv`, `findings/<step>-<n>.md` from reviewers, `report.md`. Spawned reviewers write their full review there and return at most 10 lines.

## Steps

### 1. Pin
`git fetch origin main --tags`; resolve `from` and `to` to shas and use only those shas from here on (zsh: `"${TO}:path"`, never `"$TO:path"`). Record CI on `to` (`gh run list -c <to-sha>`). Main red at `to` → that failure is finding #1, P1.
**Done when** both shas and the CI result are written at the top of `report.md`.

### 2. Inventory
Run, in the background and under `nice -n 19`: `~/.claude/skills/reviewing-releases/inventory.sh <from-sha> <to-sha> <workdir>/files.tsv > <workdir>/inventory.tsv` (about 1.5 s per PR). One row per first-parent commit: PR, author, approved head, merged head, **drift** (`none`, `after-approval`, `no-approval`, `rewritten`), own commits after approval, merges of main whose conflict resolution is non-empty, file count; `files.tsv` holds (pr, path) for what each row changed at its merge.
**Done when** every first-parent commit in `from..to` is a row in `inventory.tsv` and has its paths in `files.tsv`.

### Run steps 3–8
`python3 ~/.claude/skills/reviewing-releases/args.py <workdir> <owner/repo> <repo path> <from-sha> <to-sha>`, then start the saved workflow `reviewing-releases` with the contents of `<workdir>/args.json` as `args` (a JSON object, not a string; if the name doesn't resolve, use `scriptPath: ~/.claude/workflows/reviewing-releases.js`). Before starting it, tell the owner how many reviewers its first log line will plan (drift batches, seam clusters) and that most run on Opus.
The workflow batches the work, gives each reviewer the section below for its step, verifies every P1/P2 and matches issues; it returns the verdict, findings, verification counts and coverage. Steps 3–8 below are what its reviewers read: change a step here, and the workflow follows.

### 3. Drift
For each drifting row, the reviewer reads what no approval covered:
- `after-approval`: the PR's own commits after approval (`git log -p --no-merges <approved>..<merged-head> ^<merge>^1`), plus `git show --remerge-diff <m>` for each merge of main with a non-empty resolution (`git rev-list --merges <approved>..<merged-head> ^<merge>^1`).
- `no-approval`: the whole PR (`git diff <merge>^1 <merge>`). Docs-only and translation-only PRs get a Sonnet read for false claims; code PRs get a full reviewing-prs review.
- `rewritten`: say so, and review the whole PR as `no-approval`.
Batch small drifts (under ~200 lines) several to a reviewer; give a large one its own.
**Done when** every drifting row has a findings file, or a line saying why it needs none.

### 4. Seams
A **seam** is shared ground between two or more PRs in the range: a file, a function, a struct field, a cache or counter, a config key, a stored format, a command id. Find them from `files.tsv` (paths in two or more PRs), then, inside those files, the functions and state each PR changed (`git diff -U0 <merge>^1 <merge> -- <path>`, hunk headers and `+` lines).
Group seams into clusters by subsystem (one cluster = one reviewer, up to ~3,000 changed lines). Each reviewer reads the cluster's code **at `to`**, knowing which PR wrote which part, and asks across PRs the questions reviewing-prs asks within one: Keyed state, Other actors, Captured once / used many, Guards and postchecks, Concurrency and ordering, Compatibility. The central question: does PR B's code, as merged, still hold PR A's invariant, and does A's test still cover the path B added?
Also look for state one PR added that another PR's code, merged after it, reads or writes without knowing (grep the new names across the range).
**Done when** every path in two or more PRs is in a cluster or marked trivial (docs, `.po`, fragments) with the reason.

### 5. Hotspots
A **hotspot** is a risk area seen whole across the range. Take the areas from reviewing-prs step 7 and the repo's own rules (`CLAUDE.md`, `AGENTS.md`, privacy and security docs): typically credentials and secrets, deletion and sync, parsers of hostile input, network and privacy, persistence and stored formats. Map the range's changed paths onto areas; one Opus reviewer per area with changes, reading `git diff <from> <to> -- <area paths>` and the code around it at `to`, on every reviewing-prs axis. Over ~5,000 changed lines in an area: split it by directory.
A second blind Opus reviewer on any area marked security-sensitive by the repo's rules (secrets, sign-in, encryption, deletion), with no sight of the first.
**Done when** every changed non-doc path belongs to an area or is listed as low-risk, and each area with changes has its findings file.

### 6. Sweeps
Mechanical checks of the repo's hard rules over the lines the range **added** (`git diff <from> <to>` `+` lines, non-test files): each "never" rule in `CLAUDE.md`/`AGENTS.md` that a grep can catch (panic calls, `unsafe`, indexing where `get()` is the rule, secrets in `Debug`/logs, plain-text connections, inline test modules, unmarked UI strings). Run them yourself; hand only the hits to a Sonnet reviewer to sort real from false.
**Done when** each greppable rule has a command and a hit count in `report.md`.

### 7. Claims
Every claim the release will make, checked against code at `to`: release-note fragments, docs revision and progress fragments, gap and parity rows moved in the range, the beta checklist. One Sonnet reviewer; a claim about a feature that isn't there, or a limit or default the code doesn't have, is a finding (reviewing-prs "Docs and comments match code").
**Done when** every fragment and moved row added in the range is marked true, false or partly true, with a line.

### 8. Verify
Collect findings from steps 3–7, merge duplicates, drop those already fixed at `to`. For each P1/P2, follow reviewing-prs step 8: one fresh Opus subagent per claim with only the claim, `file:line`, the repo and the `to` sha. Refuted → drop or downgrade; can't tell → Plausible.
Then for each surviving finding search open issues and PRs (`gh issue list --search`, `gh pr list --search`) and note any that already cover it.
**Done when** every P1/P2 has a verifier verdict and every finding has an issue/PR match or "none".

### 9. Report
From the workflow's result, write `report.md`, then show it to the owner:
```
Range: <from> (<sha>) .. <to> (<sha>) — CI at to: <result, link>
Verdict: Ship | Ship after fixes | Hold   (Hold = any confirmed P1; Ship after fixes = any confirmed P2)
Inventory: N PRs (drift: a none, b after-approval, c no-approval, d rewritten), M direct commits
Findings: [P1|P2|P3] file:line — step (drift #PR | seam #A×#B | hotspot <area> | sweep | claim) — Confirmed | Plausible — scenario — fix — existing issue/PR
Verification: N sent, N confirmed, N refuted, N can't tell
Coverage: per step, what was read in full / skimmed / not read
Not checked: always includes "nothing built or run"
```
Offer, finding by finding, to open an issue or comment on an existing one; post nothing without the owner's yes on the exact text.

## Running it
- The workflow runs at most 6 reviewers at once and picks models itself (Opus for drift in code, seams, hotspots, verifiers; Sonnet for docs drift, sweeps, claims, issue matching). The packing rules (about 25 code files per drift reviewer, about 25 seam paths per cluster) live in `~/.claude/workflows/reviewing-releases.js`.
- Reviewers fetch objects into `refs/review/*` only if needed and delete them; nothing checks out or edits the owner's tree.
- Re-run after a stop: `Workflow({scriptPath, resumeFromRunId})` replays finished reviewers from cache.

## Learning from misses
When a bug ships in a release this skill reviewed, find the step that should have caught it. If one should have, sharpen its "Done when". If none would have, add a step or a seam kind. Put the release tag in the commit that changes this skill.
