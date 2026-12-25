"""T-VOC-09 on a migrated database: a character keeps its voice after an edit of its card, a restored version, another
character, another model, a restart and a restored backup, until the user chooses another one. Also the preview, which
stores nothing (ADR 0095)."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.persistence.database import create_database_engine
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.speech_runtime import (
    SpeakRequest,
    SpeechFailedError,
    SpeechLanguage,
    SpeechModelMissingError,
    SpeechState,
    Transcript,
)
from lyrveil.services import character_voices
from lyrveil.services.character_voices import CharacterVoiceService, voice_to_speak_with
from lyrveil.services.characters import CharacterService
from lyrveil.settings import Settings
from lyrveil.voice.catalog import CharacterVoice, VoiceModel

URL = "/api/v1/characters"
NOW = "2026-11-07T10:00:00.000Z"
MODEL = VoiceModel("supertonic-3", "a" * 64)
NEWER = VoiceModel("supertonic-4", "b" * 64)


class Mouth:
    """A SpeechRuntime that only speaks: it answers `says`, raises it, or never ends when it is None."""

    def __init__(self, says: bytes | Exception | None = b"RIFF") -> None:
        self.says = says
        self.asked: list[SpeakRequest] = []

    async def state(self) -> SpeechState:
        return SpeechState(transcription="missing", speech="ready")

    async def transcribe(self, recording: bytes, language: SpeechLanguage) -> Transcript:
        raise NotImplementedError

    async def speak(self, request: SpeakRequest) -> bytes:
        self.asked.append(request)
        if self.says is None:
            await anyio.sleep_forever()
        if isinstance(self.says, Exception):
            raise self.says
        assert self.says is not None
        return self.says


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.fixture
def app(settings: Settings, migrated: Engine) -> FastAPI:
    return create_app(settings, migrated, voice_model=MODEL)


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="http://localhost:4200")


def card(
    name: str = "Nerea", trait: str = "Dolce e timida", gender: str = "femminile", age: int = 27
) -> dict[str, Any]:
    return {
        "identity": {"first_name": name, "age": age, "grammatical_gender": gender},
        "traits": [{"category": "main_trait", "description": trait}],
    }


def new_character(engine: Engine, **fields: Any) -> str:
    return CharacterService(engine).create(card(**fields)).id


def speaks(engine: Engine, character_id: str, model: VoiceModel = MODEL) -> CharacterVoice:
    """Returns the voice that a spoken message of the character has."""
    return write(engine, lambda connection: voice_to_speak_with(connection, character_id, model, NOW))


def voices_stored(engine: Engine) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text("SELECT count(*) FROM character_voices")).scalar_one())


def test_a_character_has_no_voice_until_it_speaks_and_then_keeps_it(client: TestClient, migrated: Engine) -> None:
    character = new_character(migrated)
    shown = client.get(f"{URL}/{character}/voice").json()
    assert shown["current"] is None
    assert shown["suggested"] == {"voice": "F5", "speed": 0.98}
    assert len(shown["voices"]) == 10
    assert shown["voices"][0] == {
        "voice": "F5",
        "gender": "female",
        "energy": "calm",
        "warmth": "warm",
        "tone": "medium",
        "age": "adult",
        "fits": True,
        "reasons": ["energy_calm", "warmth_warm"],
        "used_by": [],
    }
    assert voices_stored(migrated) == 0

    first = speaks(migrated, character)
    assert (first.voice, first.speed, first.steps, first.chosen_by, first.version_no) == ("F5", 0.98, 8, "rules", 1)
    assert speaks(migrated, character) == first
    assert voices_stored(migrated) == 1
    assert client.get(f"{URL}/{character}/voice").json()["current"] == {
        "voice": "F5",
        "speed": 0.98,
        "chosen_by": "rules",
        "created_at": NOW,
    }


def test_nothing_but_the_user_changes_the_voice(client: TestClient, migrated: Engine) -> None:
    character = new_character(migrated)
    first = speaks(migrated, character)
    # Another card, for which the rules would choose another voice.
    changed = client.put(f"{URL}/{character}", json=card(trait="Solare e vivace", age=22))
    assert changed.status_code == 200, changed.text
    after = client.get(f"{URL}/{character}/voice").json()
    assert (after["suggested"]["voice"], after["current"]["voice"]) == ("F2", "F5")
    assert speaks(migrated, character) == first
    # Even one that says another gender: the user decides what that means for the voice.
    client.put(f"{URL}/{character}", json=card(gender="maschile"))
    assert speaks(migrated, character) == first
    assert client.post(f"{URL}/{character}/versions/1/restore").status_code == 200
    assert speaks(migrated, character) == first
    # Another model of the voices keeps the name, the pace and the seed.
    assert speaks(migrated, character, NEWER) == first
    # So does another character that suits the same voice.
    speaks(migrated, new_character(migrated, name="Alba"))
    assert speaks(migrated, character) == first


def test_the_voice_is_the_same_after_a_restart_and_a_restored_backup(
    migrated: Engine, database_path: Path, tmp_path: Path
) -> None:
    character = new_character(migrated)
    first = speaks(migrated, character)
    copy = tmp_path / "restored" / "lyrveil.sqlite3"
    copy.parent.mkdir()
    with closing(sqlite3.connect(database_path)) as source, closing(sqlite3.connect(copy)) as target:
        source.backup(target)
    migrated.dispose()
    for path in (database_path, copy):
        opened = create_database_engine(path)
        assert speaks(opened, character) == first
        opened.dispose()


def test_two_characters_share_a_voice_only_when_none_is_free(client: TestClient, migrated: Engine) -> None:
    women = [new_character(migrated, name=f"Nerea{number}") for number in range(6)]
    voices = [speaks(migrated, character).voice for character in women]
    assert set(voices[:5]) == {"F1", "F2", "F3", "F4", "F5"}
    assert voices[0] == voices[5] == "F5"
    man = new_character(migrated, name="Elio", gender="maschile")
    assert speaks(migrated, man).voice.startswith("M")
    # Every other character that speaks with a voice is named, an archived one too.
    assert client.post(f"{URL}/{women[0]}/archive").status_code == 200
    shown = client.get(f"{URL}/{women[1]}/voice").json()["voices"]
    [shared] = [voice for voice in shown if voice["voice"] == "F5"]
    assert sorted((user["name"], user["id"]) for user in shared["used_by"]) == [
        ("Nerea0", women[0]),
        ("Nerea5", women[5]),
    ]


def test_the_user_chooses_any_voice_and_its_pace(client: TestClient, migrated: Engine) -> None:
    character = new_character(migrated)
    chosen = client.put(f"{URL}/{character}/voice", json={"voice": "M2", "speed": 1.15})
    assert chosen.status_code == 200, chosen.text
    current = chosen.json()["current"]
    assert (current["voice"], current["speed"], current["chosen_by"]) == ("M2", 1.15, "user")
    [other] = [voice for voice in chosen.json()["voices"] if voice["voice"] == "M2"]
    assert other["fits"] is False
    # Without a pace the character keeps its own, and the same choice twice is one.
    client.put(f"{URL}/{character}/voice", json={"voice": "F1"})
    client.put(f"{URL}/{character}/voice", json={"voice": "F1", "speed": 1.15})
    spoken = speaks(migrated, character)
    assert (spoken.voice, spoken.speed, spoken.version_no) == ("F1", 1.15, 2)
    # A voice that the rules gave becomes the user's when the user confirms it.
    second = new_character(migrated, name="Alba")
    given = speaks(migrated, second)
    client.put(f"{URL}/{second}/voice", json={"voice": given.voice})
    confirmed = speaks(migrated, second)
    assert (confirmed.voice, confirmed.speed, confirmed.seed) == (given.voice, given.speed, given.seed)
    assert (confirmed.chosen_by, confirmed.version_no) == ("user", 2)

    refused = ({"voice": "F6"}, {"voice": "F1", "speed": 0.7}, {"voice": "F1", "speed": 1.3}, {"voice": "F1", "b": 1})
    for body in refused:
        assert client.put(f"{URL}/{character}/voice", json=body).status_code == 422
    assert client.put(f"{URL}/unknown/voice", json={"voice": "F1"}).status_code == 404
    assert client.get(f"{URL}/unknown/voice").status_code == 404


def test_the_history_of_the_voices_is_never_rewritten(migrated: Engine) -> None:
    speaks(migrated, new_character(migrated))
    with pytest.raises(IntegrityError):
        write(migrated, lambda connection: connection.execute(text("UPDATE character_voices SET voice = 'M1'")))


def test_a_copy_and_an_exported_file_have_no_voice_and_a_purge_takes_it(client: TestClient, migrated: Engine) -> None:
    character = new_character(migrated)
    speaks(migrated, character)
    copy = CharacterService(migrated).duplicate(character).id
    assert client.get(f"{URL}/{copy}/voice").json()["current"] is None
    # The copy suits the same voice, and gets one of its own.
    assert speaks(migrated, copy).voice != "F5"
    CharacterService(migrated).purge(character)
    assert voices_stored(migrated) == 1
    assert client.get(f"{URL}/{character}/voice").status_code == 404


def test_a_preview_says_one_sentence_and_stores_nothing(client: TestClient, app: FastAPI, migrated: Engine) -> None:
    character = new_character(migrated)
    mouth = Mouth(b"RIFF-sound")
    app.state.speech = mouth
    heard = client.post(f"{URL}/{character}/voice/preview", json={"voice": "F2", "speed": 1.1})
    assert (heard.status_code, heard.content) == (200, b"RIFF-sound")
    assert (heard.headers["content-type"], heard.headers["cache-control"]) == ("audio/wav", "no-store")
    client.post(f"{URL}/{character}/voice/preview", json={"voice": "F5"})
    first, second = mouth.asked
    assert (first.voice, first.speed, first.language) == ("F2", 1.1, "it")
    assert first.text == "Ciao, sono Nerea. Se ti va, da adesso ti parlo con questa voce."
    # A preview sounds as the messages will: the same steps and seed.
    spoken = speaks(migrated, character)
    assert (second.voice, second.speed, second.steps, second.seed) == (
        spoken.voice,
        spoken.speed,
        spoken.steps,
        spoken.seed,
    )
    assert voices_stored(migrated) == 1
    assert client.post(f"{URL}/unknown/voice/preview", json={"voice": "F2"}).status_code == 404


def test_the_name_in_a_preview_is_only_what_can_be_said_and_english_has_its_own_sentence(migrated: Engine) -> None:
    raw = card(name="Al\u200bba\tMaria")
    raw["identity"]["primary_language"] = "en"
    character = CharacterService(migrated).create(raw).id
    wanted = CharacterVoiceService(migrated).preview_request(character, "F1", None)
    assert wanted.language == "en"
    assert wanted.text.startswith("Hi, I'm Al ba Maria. ")


@pytest.mark.parametrize(
    ("mouth", "code"),
    [
        (None, "SPEECH_UNAVAILABLE"),
        (Mouth(SpeechModelMissingError("missing")), "SPEECH_MODEL_MISSING"),
        (Mouth(SpeechFailedError("failed")), "SPEECH_FAILED"),
        (Mouth(None), "SPEECH_TIMEOUT"),
    ],
)
def test_a_preview_without_a_sound_says_why(
    client: TestClient,
    app: FastAPI,
    migrated: Engine,
    monkeypatch: pytest.MonkeyPatch,
    mouth: Mouth | None,
    code: str,
) -> None:
    monkeypatch.setattr(character_voices, "PREVIEW_TIMEOUT_S", 0.05)
    app.state.speech = mouth
    character = new_character(migrated)
    refused = client.post(f"{URL}/{character}/voice/preview", json={"voice": "F2"})
    assert (refused.status_code, refused.json()["code"]) == (503, code)
    assert refused.json()["detail"]
