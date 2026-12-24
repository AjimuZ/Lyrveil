# Builds the speech service's test stage from the repository root:
#   docker build -f speech/Dockerfile --target test -t lyrveil/speech-test:local .
# Regenerates speech/uv.lock after a change to speech/pyproject.toml, since uv is not installed on Windows:
#   docker build -f speech/Dockerfile --target lockfile --output type=local,dest=speech .
# Every installed package comes from uv.lock: "uv sync --locked" refuses a lock that does not match pyproject.toml.
# The image holds no model: the files come from the models volume (docs/models.md). It is ADR 0092's service on port 8200.

FROM python:3.12.16-slim-trixie@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PATH=/app/.venv/bin:$PATH
WORKDIR /app

FROM base AS uv
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.12 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1

FROM uv AS lock
COPY speech/pyproject.toml ./
RUN uv lock

FROM scratch AS lockfile
COPY --from=lock /app/uv.lock /uv.lock

FROM uv AS deps
COPY speech/pyproject.toml speech/uv.lock ./
RUN uv sync --locked --no-dev --compile-bytecode
# Both engines are native libraries that need libraries of the base image. The build stops here when one does not load,
# so an image that exists can run them.
RUN python -c "import sherpa_onnx, transcribe_cpp"

# Lint, type checks and tests run in containers of this stage, started by scripts\lyrveil.cmd test.
FROM deps AS test
RUN uv sync --locked
COPY speech/src ./src
COPY speech/tests ./tests
# The shipped catalog and the contract page, which the tests compare with the code.
COPY config/model-catalog.json ./config/model-catalog.json
COPY docs/runtime-contracts.md ./docs/runtime-contracts.md
CMD ["pytest"]

# The image of compose.yaml, selected there with "target: runtime". It holds no tests, no fakes, no development packages
# and no model. It stays the last stage, so a build without --target gets it.
FROM base AS runtime
COPY --from=deps /app/.venv /app/.venv
# The names and sizes of the model files (lyrveil_speech.profiles.DEFAULT_CATALOG).
COPY config/model-catalog.json ./config/model-catalog.json
COPY speech/src ./src
RUN python -m compileall -q src
USER 10001:10001
EXPOSE 8200
CMD ["python", "-m", "lyrveil_speech.main"]
