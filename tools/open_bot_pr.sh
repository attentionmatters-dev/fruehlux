#!/usr/bin/env bash
# Commits the working tree to a new branch and opens a pull request as the
# fruehlux-bot app, so that CI runs on it (ADR-0017). Needs GH_TOKEN set to the
# app's token and a checkout made with that token.
#
# Usage: tools/open_bot_pr.sh <branch> <title> <body> [--auto-merge]
set -euo pipefail

branch="$1" title="$2" body="$3" auto="${4:-}"

commit_changes() {
  git add -A
  # The same identity as the pull request's author. GitHub's squash merge adds the
  # commit's author as co-author; the commit hygiene check accepts only bots there.
  git -c user.name='fruehlux-bot[bot]' \
    -c user.email='367011200+fruehlux-bot[bot]@users.noreply.github.com' \
    commit -q -m "$title"
}

# True when main changed one of the files of this change after the branch was
# built: its pull request then conflicts, or would bring back an older state.
# GitHub reports a conflict late or as unknown, so this does not wait for it.
outdated() {
  local files
  mapfile -t files < <(git status --porcelain | cut -c4-)
  git fetch -q --depth 2 origin "$branch" || return 1
  git rev-parse -q --verify 'FETCH_HEAD~1' >/dev/null || return 1
  ! git diff --quiet 'FETCH_HEAD~1' HEAD -- "${files[@]}"
}

if [ -z "$(git status --porcelain)" ]; then
  echo "No changes."
  exit 0
fi
if git ls-remote --exit-code --heads origin "$branch" >/dev/null; then
  # One line per pull request: state, number, mergeable, whether auto-merge is on.
  pulls="$(gh pr list --head "$branch" --state all --json state,number,mergeable,autoMergeRequest \
    --jq '.[] | [.state, .number, .mergeable, .autoMergeRequest != null] | @tsv')"
  if open="$(grep -m1 '^OPEN' <<<"$pulls")"; then
    IFS=$'\t' read -r _ number mergeable auto_on <<<"$open"
    echo "Branch $branch exists already; its pull request #$number is still open."
    # Another pull request changed the same lines first. The branch belongs to the
    # bot, so it is built again from the current main.
    if [ "$mergeable" = "CONFLICTING" ] || outdated; then
      echo "::warning::Pull request #$number conflicts with main; renewing its branch."
      git switch -q -c "$branch"
      commit_changes
      git push -q --force origin "$branch"
    fi
    # To hold a change back, close its pull request: switching off auto-merge lasts
    # only until the next run.
    if [ "$auto" = "--auto-merge" ] && [ "$auto_on" != "true" ]; then
      echo "Turning auto-merge on again."
      gh pr merge --auto --squash "$number"
    fi
    exit 0
  fi
  if [ -n "$pulls" ]; then
    # Closed on purpose, or merged and reverted: opening it again every run
    # would ignore that decision, staying silent would hide the standstill.
    echo "::warning::Branch $branch exists, but its pull request is closed. Delete the branch to have it opened again."
    exit 0
  fi
  echo "Branch $branch exists without a pull request, an earlier run stopped halfway; opening it now."
else
  git switch -c "$branch"
  commit_changes
  git push -q origin "$branch"
fi
url="$(gh pr create --base main --head "$branch" --title "$title" --body "$body")"
echo "Opened $url"
if [ "$auto" = "--auto-merge" ]; then
  gh pr merge --auto --squash "$url"
fi
