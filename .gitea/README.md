# Gitea Actions (site overlay)

This directory exists only on our site overlay and is never sent upstream.

Gitea Actions looks for workflows in `.gitea/workflows/` first and, if that
directory exists, ignores `.github/workflows/` completely (Gitea's
`[actions] WORKFLOW_DIRS` default, checked against 1.27.2). That lets us run
our own build-and-push workflows without editing upstream's files, so merges
from upstream don't conflict here. It also means every upstream workflow we
still want, such as the tests and linters, has to be copied in.

- `black.yml`, `eslint.yml`, `tests.backend.yml`, `vitest.yml` are verbatim
  copies of the `.github/workflows/` files with the same names. Don't edit
  them here. Change the original upstream and copy it across.
- `mirrors.yml` runs `check-workflow-mirrors.sh`. The check fails when a copy
  has drifted, or when upstream adds a workflow that is neither copied nor
  listed as replaced. After merging upstream changes, fix it with
  `cp .github/workflows/<name> .gitea/workflows/<name>`.
- Upstream's Docker Hub workflows (`build_docker.*`, `upload_docker.pr.yml`)
  and its GitHub-only `comment_wrong_branch.yml` are deliberately not copied.
  `REPLACED` in the script lists them.
- `registry.*.yml` replace the Docker Hub workflows.
  - `registry.dev.yml`: on a push to `sweden-dev-overlay`, pushes
    `gitea.makeroanoke.org/critical-services/membermatters:sweden-dev-overlay`
    and `:<sha>`.
  - `registry.release.yml`: on a `vX.Y.Z` tag, pushes `:latest` and `:vX.Y.Z`.
  - `registry.pr.yml`: on a PR, builds the image and pushes nothing.

  They need the repository secrets `REGISTRY_USERNAME` and `REGISTRY_TOKEN`,
  a token with `write:package`. Actions are pinned to full commit SHAs, with
  the tag they resolved from as a trailing comment.
