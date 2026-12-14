#!/usr/bin/env bash
# Inventory of what landed on a branch between two points, for reviewing-releases.
# Usage: inventory.sh <from-ref> <to-ref> <files-out> [owner/repo]
# Also writes <files-out>: TSV of (pr, path) for every path each row changed at its merge.
# Prints TSV to stdout, one row per first-parent commit in from..to:
#   kind  pr  author  merge  merged_head  approved_head  drift  own_unreviewed  resolved_merges  files  title
# kind: pr | direct.  drift: none | after-approval | no-approval | rewritten.
# own_unreviewed: commits on the PR branch after the approved head that aren't merges of main.
# resolved_merges: merges of main into the PR after approval whose conflict resolution is non-empty.
# Read-only: git reads and gh API GETs. Needs the to-ref's objects fetched locally.
set -euo pipefail
from=${1:?from-ref}; to=${2:?to-ref}; files_out=${3:?files-out}
repo=${4:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}

printf '' > "$files_out"
printf 'kind\tpr\tauthor\tmerge\tmerged_head\tapproved_head\tdrift\town_unreviewed\tresolved_merges\tfiles\ttitle\n'
git log --first-parent --reverse --format='%H%x09%P%x09%s' "$from..$to" | while IFS=$'\t' read -r sha parents subject; do
  read -r p1 p2 _ <<<"$parents"
  pr=$(sed -nE 's/^Merge pull request #([0-9]+).*/\1/p' <<<"$subject")
  if [[ -z "$pr" || -z "${p2:-}" ]]; then
    git diff --name-only "$sha^" "$sha" | sed "s/^/direct-${sha:0:9}\t/" >> "$files_out"
    files=$(git diff --name-only "$sha^" "$sha" | wc -l)
    printf 'direct\tdirect-%s\t%s\t%s\t-\t-\tno-approval\t-\t-\t%s\t%s\n' "${sha:0:9}" "$(git log -1 --format=%an "$sha")" "${sha:0:9}" "$files" "$subject"
    continue
  fi
  meta=$(gh api "repos/$repo/pulls/$pr" --jq '[.user.login, .title] | @tsv')
  author=${meta%%$'\t'*}; title=${meta#*$'\t'}
  approved=$(gh api --paginate "repos/$repo/pulls/$pr/reviews" --jq '.[] | select(.state=="APPROVED") | .commit_id' | tail -1)
  git diff --name-only "$p1" "$sha" | sed "s/^/$pr\t/" >> "$files_out"
  files=$(git diff --name-only "$p1" "$sha" | wc -l)
  own='-'; resolved='-'
  if [[ -z "$approved" ]]; then drift=no-approval; approved='-'
  elif [[ "$approved" == "$p2" ]]; then drift=none
  elif git cat-file -e "$approved^{commit}" 2>/dev/null && git merge-base --is-ancestor "$approved" "$p2"; then
    drift=after-approval
    own=$(git rev-list --no-merges "$approved..$p2" "^$p1" | wc -l)
    resolved=0
    for m in $(git rev-list --merges "$approved..$p2" "^$p1"); do
      [[ -n "$(git show --remerge-diff --format= "$m" | head -1)" ]] && resolved=$((resolved + 1))
    done
    [[ "$own" == 0 && "$resolved" == 0 ]] && drift=none
  else drift=rewritten
  fi
  printf 'pr\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$pr" "$author" "${sha:0:9}" "${p2:0:9}" "${approved:0:9}" "$drift" "$own" "$resolved" "$files" "$title"
done
