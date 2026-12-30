#!/usr/bin/env bash
# Usage: scripts/pending-fixes.sh IMAGE
# Lists every fix IMAGE could have but does not, and exits 1 if there is any. apt judges Debian
# packages (Trivy can name a fix trixie does not ship yet); Trivy, the version Harbor runs,
# judges Python packages. Vulnerabilities with no fix are not listed.
set -euo pipefail
image=${1:?usage: scripts/pending-fixes.sh IMAGE}
trivy=aquasec/trivy:0.69.3
docker pull -q "$trivy" >/dev/null
docker image inspect "$image" >/dev/null 2>&1 || docker pull -q "$image" >/dev/null

debian=$(docker run --rm --user 0 --entrypoint sh "$image" -c \
  'apt-get update -qq >/dev/null && apt list --upgradable 2>/dev/null | tail -n +2')
python=$(docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v trivy-cache:/root/.cache \
  "$trivy" image --quiet --pkg-types library --ignore-unfixed --format template \
  --template '{{range .}}{{range .Vulnerabilities}}{{.PkgName}} {{.InstalledVersion}} -> {{.FixedVersion}} ({{.VulnerabilityID}}, {{.Severity}}){{"\n"}}{{end}}{{end}}' \
  "$image")

pending=$( { sed 's/^/debian: /' <<<"$debian"; sed 's/^/python: /' <<<"$python"; } | grep -v ': $' || true)
[[ -z $pending ]] && { echo "no pending fixes in $image"; exit 0; }
echo "$pending"
exit 1
