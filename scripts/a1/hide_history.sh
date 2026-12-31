# A1: runs once inside the issue's container, before the agent starts. Replaces the repo's git history with one commit, so the
# real fix cannot be looked up. Files that were tracked stay tracked, and other files that git would show are committed too,
# so a later diff holds only the agent's changes. The last output line is "A1_BASE <commit>".
set -euo pipefail
cd /testbed
git config --global --add safe.directory /testbed
git config --global user.name a1
git config --global user.email a1@localhost
git ls-files -z --cached --others --exclude-standard > /tmp/a1_files
rm -rf .git
git init -q
while IFS= read -r -d '' f; do
  if [ -e "$f" ] || [ -L "$f" ]; then printf '%s\0' "$f"; fi
done < /tmp/a1_files | git add -f --pathspec-from-file=- --pathspec-file-nul
GIT_AUTHOR_DATE='2000-01-01T00:00:00Z' GIT_COMMITTER_DATE='2000-01-01T00:00:00Z' git commit -q -m 'initial commit'
rm -rf /tmp/a1_files /root/.cache/pip    # pip's cache could hold other versions of a library
[ "$(git rev-list --all --count)" = 1 ]
[ -z "$(git status --porcelain)" ]
echo "A1_BASE $(git rev-parse HEAD)"
