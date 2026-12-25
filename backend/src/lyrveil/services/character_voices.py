"""CharacterVoiceService: the voice a character speaks with (ADR 0095), chosen once by the rules or by the user.

The rules of lyrveil.voice.matching only propose. `voice_to_speak_with` writes their first proposal when the character
speaks for the first time, and from then on nothing but `choose`, which the user calls, changes it: not a new card, not
a restored version, not another model, not another character.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import anyio
from sqlalchemy import Connection, Engine

from lyrveil.domain.card import CharacterCard
from lyrveil.domain.errors import DomainError, NotFoundError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import character_voices as repository
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence.character_voices import VoiceUser
from lyrveil.ports.speech_runtime import SpeakRequest, SpeechRuntime, SpeechRuntimeError, SpeechVoice
from lyrveil.voice.catalog import STEPS, CharacterVoice, VoiceModel
from lyrveil.voice.matching import RankedVoice, rank_voices, seed_for, speed_for

# How long a person waits for a preview. Another sound can be in the making, and the service makes one at a time.
PREVIEW_TIMEOUT_S = 60.0
# The one sentence of a preview, by language: short, with the character's name, and without a grammatical gender.
PREVIEW_IT = "Ciao, sono {name}. Se ti va, da adesso ti parlo con questa voce."
PREVIEW_EN = "Hi, I'm {name}. If you like, this is the voice I will talk to you with."
_NO_CHARACTER = "Il personaggio non esiste."
_FAILURES = {
    "SPEECH_UNAVAILABLE": "Il servizio della voce non risponde. Riprova tra poco.",
    "SPEECH_MODEL_MISSING": "Il modello della voce non è stato scaricato.",
    "SPEECH_TIMEOUT": "La voce è occupata o troppo lenta. Riprova tra poco.",
    "SPEECH_FAILED": "La voce non è riuscita. Riprova.",
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


class PreviewFailedError(DomainError):
    """The speech service gave no sound for a preview (503). `code` is that of the speech runtime
    (lyrveil.ports.speech_runtime), SPEECH_UNAVAILABLE when there is no service at all."""

    status = 503

    def __init__(self, code: str) -> None:
        super().__init__(_FAILURES.get(code, _FAILURES["SPEECH_FAILED"]))
        self.code = code


@dataclass(frozen=True)
class OfferedVoice:
    """One of the ten voices for a character: how it suits the card, and the other characters that speak with it."""

    ranked: RankedVoice
    used_by: tuple[VoiceUser, ...]


@dataclass(frozen=True)
class VoiceView:
    """`current` is None until the character has a voice. `voices` holds all ten, the one the rules would choose now
    first, and `suggested_speed` is the pace they would give it."""

    current: CharacterVoice | None
    voices: tuple[OfferedVoice, ...]
    suggested_speed: float


def voice_to_speak_with(connection: Connection, character_id: str, model: VoiceModel, now: str) -> CharacterVoice:
    """Returns the voice of the character. One that has none gets the first of the rules here, for good.

    Requires a write transaction: the voices in use are read and the choice is written in one step, so two characters
    that speak for the first time together do not take the same free voice. The character must exist.
    """
    chosen = repository.current(connection, character_id)
    if chosen is not None:
        return chosen
    stored = character_repository.get_card(connection, character_id)
    assert stored is not None, "a character cannot be removed while one of its messages is made"
    best = _ranked(stored.card, repository.other_users(connection, character_id), character_id)[0]
    return repository.append(
        connection,
        character_id,
        voice=best.voice.id,
        speed=speed_for(stored.card),
        steps=STEPS,
        seed=seed_for(character_id),
        model=model,
        chosen_by="rules",
        now=now,
    )


def _ranked(card: CharacterCard, users: list[VoiceUser], character_id: str) -> list[RankedVoice]:
    return rank_voices(card, Counter(user.voice for user in users), character_id)


class CharacterVoiceService:
    """Shows and changes the voice of a character of `engine`. `clock` returns the aware current time."""

    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._clock = clock

    def view(self, character_id: str) -> VoiceView:
        """Returns the voice of the character and the ten it can have. Writes nothing: a character that has never
        spoken still has none afterwards. Raises NotFoundError for an unknown character."""
        return read(self._engine, lambda connection: _view(connection, character_id))

    def choose(self, character_id: str, voice: SpeechVoice, speed: float | None, model: VoiceModel) -> VoiceView:
        """Gives the character the voice that the user chose, from its next spoken message on, and returns the view.

        The messages already spoken keep their sound. Any of the ten voices can be chosen, whatever the card says.
        Without a `speed` the character keeps the one it has, or gets that of the rules. Choosing again what the user
        already chose writes nothing. Raises NotFoundError for an unknown character.
        """
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> VoiceView:
            stored = character_repository.get_card(connection, character_id)
            if stored is None:
                raise NotFoundError(_NO_CHARACTER)
            before = repository.current(connection, character_id)
            pace = speed
            if pace is None:
                pace = speed_for(stored.card) if before is None else before.speed
            if before is None or (before.voice, before.speed, before.chosen_by) != (voice, pace, "user"):
                repository.append(
                    connection,
                    character_id,
                    voice=voice,
                    speed=pace,
                    steps=STEPS,
                    seed=seed_for(character_id),
                    model=model,
                    chosen_by="user",
                    now=now,
                )
            return _view(connection, character_id)

        return write(self._engine, work)

    def preview_request(self, character_id: str, voice: SpeechVoice, speed: float | None) -> SpeakRequest:
        """Returns what the speech service is asked for a preview: one fixed sentence with the character's name, in
        its language, with the seed of its messages. Raises NotFoundError for an unknown character."""

        def load(connection: Connection) -> tuple[CharacterCard, CharacterVoice | None]:
            stored = character_repository.get_card(connection, character_id)
            if stored is None:
                raise NotFoundError(_NO_CHARACTER)
            return stored.card, repository.current(connection, character_id)

        card, chosen = read(self._engine, load)
        pace = speed
        if pace is None:
            pace = speed_for(card) if chosen is None else chosen.speed
        english = card.identity.primary_language == "en"
        # A name is what the user typed: only what can be said reaches the service.
        name = " ".join("".join(char if char.isprintable() else " " for char in card.identity.first_name).split())
        return SpeakRequest(
            text=(PREVIEW_EN if english else PREVIEW_IT).format(name=name),
            language="en" if english else "it",
            voice=voice,
            speed=pace,
            steps=STEPS,
            seed=seed_for(character_id),
        )


async def preview_sound(runtime: SpeechRuntime | None, request: SpeakRequest) -> bytes:
    """Returns the sound of a preview, a WAV. Nothing of it is stored. It waits its turn while another sound is made.
    Raises PreviewFailedError when there is no service, it fails, or PREVIEW_TIMEOUT_S pass."""
    if runtime is None:
        raise PreviewFailedError("SPEECH_UNAVAILABLE")
    try:
        with anyio.fail_after(PREVIEW_TIMEOUT_S):
            return await runtime.speak(request)
    except TimeoutError:
        raise PreviewFailedError("SPEECH_TIMEOUT") from None
    except SpeechRuntimeError as error:
        raise PreviewFailedError(error.code) from error


def _view(connection: Connection, character_id: str) -> VoiceView:
    stored = character_repository.get_card(connection, character_id)
    if stored is None:
        raise NotFoundError(_NO_CHARACTER)
    users = repository.other_users(connection, character_id)
    return VoiceView(
        current=repository.current(connection, character_id),
        voices=tuple(
            OfferedVoice(ranked, tuple(user for user in users if user.voice == ranked.voice.id))
            for ranked in _ranked(stored.card, users, character_id)
        ),
        suggested_speed=speed_for(stored.card),
    )
