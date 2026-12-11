#!/usr/bin/env bash
# Creates the GlycoGuard issues with the GitHub CLI.
# Usage:   P1=alice P2=bob P3=carol P4=dan ./create_issues.sh owner/repo
# P1..P4 are GitHub usernames and are optional; without them issues are created unassigned.
set -euo pipefail
REPO="${1:?usage: ./create_issues.sh owner/repo}"
cd "$(dirname "$0")"
for l in must stretch start-here human-only phase-1 phase-2 phase-3 model cohere doctor nurse patient demo; do
  gh label create "$l" --repo "$REPO" --force >/dev/null
done
for f in issues/*.md; do
  title=$(sed -n '1s/^# //p' "$f")
  labels=$(sed -n 's/^<!-- labels: \(.*\) -->$/\1/p' "$f")
  owner=$(sed -n 's/^<!-- owner: \(.*\) -->$/\1/p' "$f")
  assignee="${!owner:-}"
  tmp=$(mktemp)
  tail -n +4 "$f" > "$tmp"
  args=(--repo "$REPO" --title "$title" --body-file "$tmp" --label "$labels")
  if [ -n "$assignee" ]; then args+=(--assignee "$assignee"); fi
  gh issue create "${args[@]}"
  rm -f "$tmp"
done
