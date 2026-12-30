# Probes from other repositories: FROM this image, COPY modules into /probes (on PYTHONPATH).
# The image has no pip; bring uv to add packages.
# Base images match science-platform/metrics.
FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv

FROM python:3.15-slim@sha256:94d3426f1def7db4a106a232ac121bfd975393e5dfd40a619b955fae45fe7913 AS python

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

# Build with --no-cache-filter runtime so dist-upgrade takes every Debian fix shipped since the
# base digest. SWarp and cfitsio's imcopy are for perfpulse.probes.swarp. pip goes: nothing
# installs at runtime, and its vendored packages carry their own CVEs.
RUN apt-get update \
    && apt-get dist-upgrade --yes \
    && apt-get install --yes --no-install-recommends swarp libcfitsio-bin \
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
