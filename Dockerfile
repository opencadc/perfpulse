# Probes from other repositories: FROM this image, COPY modules into /probes (on PYTHONPATH).
# The image has no pip; bring uv to add packages.
# Base images match science-platform/metrics.
FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv

FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS python

FROM python AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /build

COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

# The test stage puts the dev group beside the venv, so the venv that ships is the one tested.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv export --frozen --only-group dev --no-emit-project --no-hashes --output-file /tmp/dev.txt \
    && uv pip install --python /opt/venv/bin/python --target /opt/test --requirement /tmp/dev.txt

FROM python AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/probes

# Debian packages come from one snapshot.debian.org date, so a build is reproducible and a Debian
# fix is a one-line change; Renovate moves the date. A snapshot's Release files expire
# within days, hence no expiry check. SWarp and cfitsio's imcopy are for perfpulse.probes.swarp.
# pip goes: nothing installs at runtime, and its vendored packages carry their own CVEs.
# renovate: datasource=custom.debian-snapshot depName=debian-security versioning=regex:^(?<major>\d{8})T(?<minor>\d{6})Z$
ARG DEBIAN_SNAPSHOT=20261229T000000Z
RUN apt-get update --snapshot "$DEBIAN_SNAPSHOT" -o Acquire::Check-Valid-Until=false \
    && apt-get dist-upgrade --yes --snapshot "$DEBIAN_SNAPSHOT" \
    && apt-get install --yes --no-install-recommends --snapshot "$DEBIAN_SNAPSHOT" swarp libcfitsio-bin \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall --yes pip \
    && rm -rf /usr/local/lib/python3*/ensurepip \
    && groupadd --system --gid 65532 perfpulse \
    && useradd --system --uid 65532 --gid perfpulse --home-dir /nonexistent --shell /usr/sbin/nologin perfpulse \
    && mkdir /probes

COPY --from=builder --chown=perfpulse:perfpulse /opt/venv /opt/venv

USER perfpulse

ENTRYPOINT ["perfpulse"]

FROM runtime AS test

COPY --from=builder /opt/test /opt/test
WORKDIR /tmp/work
COPY pyproject.toml ./
COPY tests ./tests
ENV PYTHONPATH=/probes:/opt/test
ENTRYPOINT ["python", "-m", "pytest", "-p", "no:cacheprovider"]

FROM runtime
