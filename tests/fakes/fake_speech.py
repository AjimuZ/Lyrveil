"""Fake speech service: an HTTP server for exactly the routes of docs/runtime-contracts.md (Speech service), with
scripted behavior.

The answers, the limits and the codes follow the contract. The values are made up: every recording that is not silent
says `transcript`, every text becomes a steady tone whose length follows the text and the speed, and every picture gets
`look_scores`. A recording is silent when all its samples are 0.

Run it in a container with `python -m fakes.fake_speech`. It listens on port 8200 like the real service.
"""

import io
import struct
import unicodedata
import wave
from collections.abc import Callable, Sequence

from fakes.scripted_server import Reply, Request, Route, ScriptedServer, Step, json_reply, serve_forever

DEFAULT_PORT = 8200
LANGUAGES = ("it", "en")
VOICES = ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")
RECORDING_RATE = 16_000
SPOKEN_RATE = 44_100
MAX_RECORDING_BYTES = 6_000_000
# One picture of 448 x 448 pixels, 3 bytes for each.
PICTURE_BYTES = 448 * 448 * 3
# How many scores the model of the catalog gives.
LOOK_OUTPUTS = 10_861
# About the pace of Italian speech at speed 1.
_MS_FOR_A_CHARACTER = 65
# One period of a quiet triangle wave of 441 Hz: 100 samples, repeated as often as the text needs.
_PERIOD = struct.pack("<100h", *(120 * min(step, 100 - step) - 3000 for step in range(100)))

HEALTH = Route("GET", "/health")
TRANSCRIBE = Route("POST", "/v1/transcribe")
SPEAK = Route("POST", "/v1/speak")
LOOK = Route("POST", "/v1/look")

# The place of a word in the list of WD SwinV2 Tagger v3, and its score: a drawing fit for everybody, of one woman alone
# with long, wavy brown hair, brown eyes, glasses, a white shirt and jeans.
LOOK_SCORES: tuple[tuple[int, float], ...] = (
    (0, 0.94),  # rating: general
    (1, 0.05),  # rating: sensitive
    (4, 0.99),  # 1girl
    (5, 0.97),  # solo
    (6, 0.95),  # long_hair
    (20, 0.93),  # brown_hair
    (409, 0.71),  # wavy_hair
    (46, 0.9),  # brown_eyes
    (126, 0.96),  # glasses
    (57, 0.88),  # white_shirt
    (1104, 0.74),  # jeans
)


def wav(samples: bytes, rate: int) -> bytes:
    """Returns `samples`, 16-bit mono ones, as a WAV file."""
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(samples)
    return out.getvalue()


class FakeSpeech(ScriptedServer):
    """Serves the four routes of the speech service.

    `transcription`, `speech` and `look` are the model states that `GET /health` reports: "missing" makes the matching
    route answer MODEL_MISSING. `look_scores` are the scores of every picture, as pairs of the place in the model's list
    and the score; the other places get 0. Scripted steps apply per route, one request each: `reply` with a `body`
    replaces the answer, `invalid_json` cuts its JSON, `oom` answers the code FAILED, since this service has no other
    failure for it, and `crash` drops the connection and stops the fake.
    """

    ROUTES = (HEALTH, TRANSCRIBE, SPEAK, LOOK)

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        on_crash: Callable[[], None] | None = None,
        *,
        transcript: str = "Ciao, sono qui.",
        transcription: str = "ready",
        speech: str = "ready",
        look: str = "ready",
        look_scores: Sequence[tuple[int, float]] = LOOK_SCORES,
    ) -> None:
        super().__init__(host, port, on_crash)
        self.transcript = transcript
        self.transcription = transcription
        self.speech = speech
        self.look = look
        self.look_scores = look_scores

    def build(self, request: Request, step: Step | None) -> Reply:
        if step is not None and step.action == "reply" and step.body is not None:
            return json_reply(step.status, step.body)
        if step is not None and step.action == "invalid_json":
            return Reply(200, [b'{"text": "Cia'])
        if step is not None and step.action == "oom":
            return json_reply(500, {"code": "FAILED"})
        if request.route == HEALTH:
            states = {"transcription": self.transcription, "speech": self.speech, "look": self.look}
            return json_reply(200, {"status": "ok", **states})
        if request.route == TRANSCRIBE:
            return self._transcribe(request)
        if request.route == LOOK:
            return self._look(request)
        return self._speak(request)

    def _transcribe(self, request: Request) -> Reply:
        samples = _recording(request.raw)
        if samples is None or request.query.get("language", [""])[0] not in LANGUAGES:
            return json_reply(400, {"code": "AUDIO_INVALID"})
        if self.transcription != "ready":
            return json_reply(503, {"code": "MODEL_MISSING"})
        if not samples.strip(b"\0"):
            return json_reply(200, {"text": "", "speech_ms": 0, "truncated": False})
        length_ms = len(samples) // 2 * 1000 // RECORDING_RATE
        return json_reply(200, {"text": self.transcript, "speech_ms": length_ms, "truncated": False})

    def _speak(self, request: Request) -> Reply:
        body = request.body
        if not isinstance(body, dict) or not _speakable(body):
            return json_reply(400, {"code": "TEXT_INVALID"})
        if self.speech != "ready":
            return json_reply(503, {"code": "MODEL_MISSING"})
        seconds = len(body["text"]) * _MS_FOR_A_CHARACTER / 1000 / body["speed"]
        periods = max(1, round(seconds * SPOKEN_RATE / 100))
        return Reply(200, [wav(_PERIOD * periods, SPOKEN_RATE)], "audio/wav")

    def _look(self, request: Request) -> Reply:
        if len(request.raw) != PICTURE_BYTES:
            return json_reply(400, {"code": "PICTURE_INVALID"})
        if self.look != "ready":
            return json_reply(503, {"code": "MODEL_MISSING"})
        scores = [0.0] * LOOK_OUTPUTS
        for place, score in self.look_scores:
            scores[place] = score
        return Reply(200, [struct.pack(f"<{LOOK_OUTPUTS}f", *scores)], "application/octet-stream")


def _recording(raw: bytes) -> bytes | None:
    """Returns the samples of a WAV that the contract accepts, or None for any other body."""
    if len(raw) > MAX_RECORDING_BYTES:
        return None
    try:
        with wave.open(io.BytesIO(raw), "rb") as reader:
            shape = (reader.getnchannels(), reader.getsampwidth(), reader.getframerate())
            samples = reader.readframes(reader.getnframes())
    except (wave.Error, EOFError, ValueError, RuntimeError):
        return None
    seconds = len(samples) / 2 / RECORDING_RATE
    return samples if shape == (1, 2, RECORDING_RATE) and 1 <= seconds <= 180 else None


def _speakable(body: dict[str, object]) -> bool:
    """Returns True for a request to speak that has every field of the contract, within its limits, and no other."""
    if set(body) != {"text", "language", "voice", "speed", "steps", "seed"}:
        return False
    text, speed = body["text"], body["speed"]
    return (
        isinstance(text, str)
        and 1 <= len(text) <= 900
        and any(character.isalnum() for character in text)
        # Line breaks and the other white space become spaces, so only the rest of the control characters is refused.
        and not any(unicodedata.category(character) == "Cc" for character in " ".join(text.split()))
        and body["language"] in LANGUAGES
        and body["voice"] in VOICES
        and isinstance(speed, int | float)
        and not isinstance(speed, bool)
        and 0.5 <= speed <= 2.0
        and _whole(body["steps"], 2, 16)
        and _whole(body["seed"], 0, 2_147_483_647)
    )


def _whole(value: object, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


if __name__ == "__main__":
    serve_forever(FakeSpeech, DEFAULT_PORT)
