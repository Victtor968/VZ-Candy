ARG PYTHON_IMAGE=python:3.14.10-trixie@sha256:3c38ffc2e3964fa70b617e37f659fbfe6efc6bc6cebf3d5124afb6a7415d9163
FROM ${PYTHON_IMAGE} AS base

WORKDIR /workspace

ENV PYTHONDONTWRITEBYTECODE=1 \
    RUFF_NO_CACHE=true \
    COVERAGE_FILE=/tmp/.coverage
COPY requirements.txt requirements-dev.txt requirements.test.txt /requirements/

# Floating canary. Require the exact Core and matching fixture release.
FROM base AS stable
ARG HA_VERSION
RUN --mount=type=cache,target=/root/.cache/pip \
    test -n "$HA_VERSION" \
    && python -m pip install --prefer-binary \
        "homeassistant==$HA_VERSION" "pytest-homeassistant[bluetooth]==$HA_VERSION" \
        -r /requirements/requirements-dev.txt -r /requirements/requirements.test.txt
RUN --network=none python -m pip check

FROM base AS minimum
ARG TEST_LOCK=requirements-3.14.lock
COPY docker/build-backends.lock docker/${TEST_LOCK} /requirements/
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --require-hashes --no-deps --only-binary=:all: \
        -r /requirements/build-backends.lock \
    && python -m pip install --require-hashes --no-deps --no-build-isolation \
        -r /requirements/${TEST_LOCK}

RUN --network=none python -m pip check \
    && python -m pip install --dry-run --no-index \
        -r /requirements/requirements-dev.txt -r /requirements/requirements.test.txt
