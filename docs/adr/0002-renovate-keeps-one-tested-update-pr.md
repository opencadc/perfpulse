# Renovate keeps one tested update pull request; a person merges

## Context

The v0.2.0 image shipped with 100 fixable vulnerabilities: 92 in Debian packages frozen under a
digest-pinned base, 8 in pip's vendored packages. Dependabot's updates were `chore(deps)`
commits, which cut no release. A custom nightly workflow that replaced it opened its pull
request with `GITHUB_TOKEN`, so its CI run waited for a maintainer's approval and the workflow
dispatched a second run itself.

## Decision

- **Renovate is the only update tool.** It runs self-hosted in Actions (`renovate.yml`) as an
  opencadc GitHub App, so CI runs on its pull requests and it may update workflow files.
- **One pull request carries every update**: Python packages, the Dockerfile base images by tag
  and digest, the Debian snapshot date (a `# renovate:` ARG read from `snapshot.debian.org`), and
  the Actions pins. Renovate cannot group lock file maintenance with other updates, so a
  post-upgrade `uv lock --upgrade` on that branch refreshes the whole lock. Commits are
  `fix(deps):`, so merging one cuts a patch release.
- **Debian packages come from one `snapshot.debian.org` date** (`DEBIAN_SNAPSHOT`), so a build
  is reproducible and a Debian fix is a one-line diff. pip is removed from the runtime.
- **Tests are the gate.** CI builds the image from the pull request and runs the suite inside it;
  the release does the same on the pushed digest. No vulnerability scanner gates either; Harbor
  still scans what is pushed.
- **A person merges** the update pull request and the release pull request.

## Consequences

- A new Debian snapshot appears every few hours, so the pull request moves on every run.
- The release workflow is not run by CI, so an update to an action only it uses (cosign, QEMU,
  login, build-push) is first exercised by the next release.
- With no gate, a release made while the update pull request is unmerged can ship fixable
  vulnerabilities.
