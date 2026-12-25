ARG PYTHON_IMAGE=python:3.14.10-trixie@sha256:3c38ffc2e3964fa70b617e37f659fbfe6efc6bc6cebf3d5124afb6a7415d9163
FROM ${PYTHON_IMAGE}

ARG TEST_LOCK=requirements-3.14.lock

WORKDIR /workspace

COPY docker/build-backends.lock docker/${TEST_LOCK} /requirements/
COPY requirements.txt requirements-dev.txt requirements.test.txt /requirements/
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --require-hashes --no-deps --only-binary=:all: \
        -r /requirements/build-backends.lock \
    && python -m pip install --require-hashes --no-deps --no-build-isolation \
        -r /requirements/${TEST_LOCK}

RUN --network=none python -m pip check \
    && python -m pip install --dry-run --no-index \
        -r /requirements/requirements-dev.txt -r /requirements/requirements.test.txt

ENV PYTHONDONTWRITEBYTECODE=1 \
    RUFF_NO_CACHE=true \
    COVERAGE_FILE=/tmp/.coverage
