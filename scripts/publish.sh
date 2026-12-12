#!/usr/bin/env bash
# Publish the local repo to GitHub and refresh the Pages branch.
#
# Preconditions (both need the account owner):
#   1. an empty PUBLIC repository exists, e.g. ssydaily05-pixel/binwise-collection
#   2. Settings -> Pages -> Source: "Deploy from a branch" -> gh-pages / (root)
#
# The Pickle GitHub integration can push to an existing repository but cannot
# create one ("Resource not accessible by integration (createRepository)").
set -euo pipefail
REPO="${1:-ssydaily05-pixel/binwise-collection}"
cd "$(dirname "$0")/.."

python3 -m engine.cli build --out site/data
python3 -m engine.cli standalone

git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$REPO.git"
git add -A
git -c user.name="ssydaily05-pixel" -c user.email="ssydaily05-pixel@users.noreply.github.com" \
    commit -m "Refresh dashboard data and single-file build" || true
git push -u origin HEAD:main

# GitHub Pages serves the gh-pages branch; keep it identical to the site folder.
git branch -f gh-pages HEAD
git push -f origin gh-pages
echo "pushed. enable Pages (gh-pages / root) if it is not live yet:"
echo "  https://github.com/$REPO/settings/pages"
