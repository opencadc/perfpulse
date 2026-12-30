# Releases are gated on pending fixes and refreshed nightly; a person merges

## Context

The v0.2.0 image shipped with 467 known vulnerabilities, 100 of them fixable. 92 were Debian
packages frozen by a digest-pinned base that never ran `apt-get upgrade`, and 8 were in packages
vendored by pip, which the runtime does not use. Merged dependency updates were `chore(deps)`
commits, which never cut a release, so even accepted updates did not ship. The release also died
pushing the chart to Harbor's `/chartrepo` API, which Harbor no longer serves (HTTP 405).

## Decision

- **The gate is "no installable fix left unapplied".** `aquasecurity/trivy-action`, running the
  Trivy version Harbor runs with `ignore-unfixed`, fails the image on any vulnerability with a fix.
  Vulnerabilities with no fix are reported by Harbor, never gated.
- **Debian packages come from one `snapshot.debian.org` date** (`DEBIAN_SNAPSHOT` in the
  Dockerfile): the `runtime` stage runs `apt-get dist-upgrade` against it, so a build is
  reproducible and a Debian fix is a one-line diff. pip is removed from the runtime.
- **Tests run inside the image.** The `test` stage is the runtime image plus the dev group beside
  its venv. At release it is built on the pushed digest, so the tested bytes are the shipped ones.
- **Nothing is tagged before the gate.** The release pushes by digest, tests and gates that
  digest, then tags, attests and signs it, copies it to `images.canfar.net`, and pushes the chart
  to `oci://images.opencadc.org/platform/charts`, signed by digest.
- **A nightly workflow keeps one `fix(deps): nightly refresh` pull request** with the upgraded
  `uv.lock`, current base digests, and today's snapshot date when Trivy finds a Debian fix the
  pinned date misses. It dispatches CI itself, because pull requests
  opened with `GITHUB_TOKEN` start no `pull_request` run. Dependabot keeps only action pins.
- **A person merges** the refresh PR and the release PR. Nothing merges itself.

## Consequences

- A Debian-only fix reaches a release after two merges: the refresh PR, then the release PR.
- Trivy can name a Debian fix before Debian ships it; until it ships, the refresh moves the date
  every night to no effect.
- The SWarp stack (cfitsio, libcurl, Kerberos) carries most unfixable findings. Moving it to its
  own image is deferred.
