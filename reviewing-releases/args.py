#!/usr/bin/env python3
"""Plan the reviewing-releases workflow from inventory.tsv and files.tsv.
Usage: args.py <workdir> <owner/repo> <repo path> <from-sha> <to-sha>
Writes one scope file per reviewer under <workdir>/scopes/ and prints the small JSON object to pass
as the workflow's args (also saved as <workdir>/args.json)."""
import csv, json, os, re, sys

workdir, repo, repo_path, frm, to = sys.argv[1:6]
DOCSY = re.compile(r'(^docs/|\.md$|\.po$|\.pot$|release-notes\.d/|log\.d/|^contributors/|ATTRIBUTION)')
DRIFT_CAP, SEAM_CAP, DOCS_BATCH = 25, 25, 8  # code files per drift reviewer, seam paths per cluster, docs-only PRs per reviewer

with open(f'{workdir}/inventory.tsv') as f:
    rows = list(csv.DictReader(f, delimiter='\t'))
files = {}
with open(f'{workdir}/files.tsv') as f:
    for line in f:
        pr, path = line.rstrip('\n').split('\t', 1)
        files.setdefault(pr, []).append(path)
assert set(files) <= {r['pr'] for r in rows}, 'files.tsv names a row the inventory lacks'
code = lambda r: [p for p in files.get(r['pr'], []) if not DOCSY.search(p)]

os.makedirs(f'{workdir}/scopes', exist_ok=True)
def scope(name, text):
    path = f'{workdir}/scopes/{name}.md'
    with open(path, 'w') as f:
        f.write(text)
    return path

def pack(items, size, cap):
    out, cur, n = [], [], 0
    for x in items:
        s = size(x)
        if cur and n + s > cap:
            out.append(cur); cur, n = [], 0
        cur.append(x); n += s
    if cur:
        out.append(cur)
    return out

def row_text(r):
    return (f"- #{r['pr']} by {r['author']} \"{r['title']}\": merge {r['merge']}, merged head {r['merged_head']}, "
            f"approved head {r['approved_head']}, drift {r['drift']}, own commits after approval {r['own_unreviewed']}, "
            f"resolved main merges {r['resolved_merges']}, code files {len(code(r))}")

# Drift (step 3)
drifting = [r for r in rows if r['drift'] != 'none']
docs = [r for r in drifting if r['drift'] == 'no-approval' and files.get(r['pr']) and not code(r)]
code_rows = sorted((r for r in drifting if r not in docs), key=lambda r: len(code(r)))
jobs = []
for b in pack(code_rows, lambda r: max(1, len(code(r))), DRIFT_CAP):
    label = 'drift-' + '-'.join(r['pr'] for r in b)[:60]
    jobs.append({'step': 3, 'label': label, 'model': 'opus', 'scope': scope(label, '\n'.join(map(row_text, b)) + '\n')})
for i in range(0, len(docs), DOCS_BATCH):
    b = docs[i:i + DOCS_BATCH]
    label = f'drift-docs-{i // DOCS_BATCH + 1}'
    jobs.append({'step': 3, 'label': label, 'model': 'sonnet', 'scope': scope(label,
        '\n'.join(map(row_text, b)) + '\nThese PRs change docs or translations only: check every claim against the code at the to sha, and the .po rules in the repo CLAUDE.md.\n')})

# Seams (step 4): paths in 2+ rows, grouped by first two segments, packed
by_path = {}
for pr, ps in files.items():
    for p in ps:
        by_path.setdefault(p, []).append(pr)
seam = sorted(p for p, prs in by_path.items() if len(prs) > 1 and not DOCSY.search(p))
trivial = [p for p, prs in by_path.items() if len(prs) > 1 and DOCSY.search(p)]
subs = {}
for p in seam:
    subs.setdefault('/'.join(p.split('/')[:2]), []).append(p)
units = [(k, ps[i:i + SEAM_CAP]) for k, ps in sorted(subs.items()) for i in range(0, len(ps), SEAM_CAP)]
merge_of = {r['pr']: r['merge'] for r in rows}
for n, group in enumerate(pack(units, lambda u: len(u[1]), SEAM_CAP), 1):
    paths = [p for _, ps in group for p in ps]
    prs = sorted({pr for p in paths for pr in by_path[p]})
    label = f'seam-{n}-' + '+'.join(dict.fromkeys(k.split('/')[-1] for k, _ in group))[:50]
    text = '\n'.join(f"- {p}: {', '.join('#' + pr for pr in by_path[p])}" for p in paths)
    text += '\n\nMerge commit of each PR: ' + ', '.join(f'#{pr} {merge_of[pr]}' for pr in prs) + '\n'
    jobs.append({'step': 4, 'label': label, 'model': 'opus', 'scope': scope(label, text)})

for j in jobs:
    j.pop('scope')  # the workflow finds it at <workdir>/scopes/<label>.md
plan = {'repo': repo, 'repoPath': repo_path, 'from': frm, 'to': to, 'workdir': workdir, 'jobs': jobs,
        'summary': f"{len(rows)} rows; drift: {len(code_rows)} code PRs in {sum(j['step'] == 3 and j['model'] == 'opus' for j in jobs)} batches, "
                   f"{len(docs)} docs-only PRs; seams: {len(seam)} paths in {sum(j['step'] == 4 for j in jobs)} clusters, "
                   f"{len(trivial)} doc/translation seam paths left out as trivial"}
with open(f'{workdir}/args.json', 'w') as f:
    json.dump(plan, f)
print(json.dumps(plan))
