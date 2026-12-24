# Builds the image of the three HTTP fakes for compose.test.yaml, from the repository root:
#   docker build -f tests/fakes/Dockerfile -t lyrveil/fakes:test .
# It is a test image and no service of compose.yaml uses it. It holds only the standard-library fakes: fake_docker and
# fake_nvml import the orchestrator and run in its test stage. The same image serves both runtimes and the speech
# service, and the command picks the fake: fakes.fake_kobold (port 5001, the default), fakes.fake_comfy (port 8188) or
# fakes.fake_speech (port 8200).

FROM python:3.12.16-slim-trixie@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app
WORKDIR /app
COPY tests/fakes/__init__.py tests/fakes/scripted_server.py tests/fakes/fake_kobold.py tests/fakes/fake_comfy.py \
    tests/fakes/fake_speech.py ./fakes/
USER 10001:10001
EXPOSE 5001 8188 8200
CMD ["python", "-m", "fakes.fake_kobold"]
