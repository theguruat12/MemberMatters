#!/bin/sh
# Site-specific (overlay only, never upstream).
#
# Gitea Actions reads .gitea/workflows/ and, when that directory exists,
# ignores .github/workflows/ entirely. Upstream's check workflows are
# therefore copied here verbatim, and this script fails when a copy has
# drifted from its .github original or when upstream has added a workflow we
# have neither copied nor deliberately replaced.
#
# Fix a failure by copying the file across:
#   cp .github/workflows/<name> .gitea/workflows/<name>
# or, if the workflow cannot work here, by adding it to REPLACED below.
#
# Run from the repository root.

# Upstream workflows that are deliberately NOT mirrored:
# - build_docker.*, upload_docker.pr: push to Docker Hub. registry.*.yml
#   build and push to our own registry instead.
# - comment_wrong_branch: GitHub-only PR comment bot for upstream's
#   main/dev branch policy.
REPLACED="
build_docker.dev.yml
build_docker.pr.yml
build_docker.release.yml
upload_docker.pr.yml
comment_wrong_branch.yml
"

status=0
for src in .github/workflows/*.yml .github/workflows/*.yaml; do
    [ -e "$src" ] || continue
    name=$(basename "$src")
    if printf '%s\n' "$REPLACED" | grep -qxF "$name"; then
        continue
    fi
    copy=".gitea/workflows/$name"
    if [ ! -e "$copy" ]; then
        echo "::error file=$src::$name exists upstream but has no copy in .gitea/workflows/, so it never runs on Gitea"
        status=1
    elif ! cmp -s "$src" "$copy"; then
        echo "::error file=$copy::$copy differs from $src"
        diff -u "$src" "$copy"
        status=1
    else
        echo "ok: $name"
    fi
done
exit $status
