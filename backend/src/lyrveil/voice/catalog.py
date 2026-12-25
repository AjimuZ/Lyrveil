"""The ten voices a character can speak with, what each one sounds like, the model they belong to, and the voice that
one character has (ADR 0095).

The attributes come from what the maker writes about each voice
(github.com/supertone-oss-archive/supertonic-py, docs/voices.md). That page is older than version 3 of the model, so a
person has to confirm them by listening (docs/pending-checks.md, Speech). All ten sound adult. A voice is only a name:
nothing here, and nothing that calls this module, takes a recording.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from lyrveil.catalog import Catalog
from lyrveil.ports.speech_runtime import SpeechVoice

VoiceGender = Literal["female", "male"]
Energy = Literal["calm", "steady", "lively"]
Warmth = Literal["cool", "neutral", "warm"]
Tone = Literal["low", "medium", "bright"]
VoiceAge = Literal["young", "adult", "mature"]

# How often the model refines the sound of a text. A clip and a voice store it, so a later value changes neither.
STEPS = 8
# The pace that the rules give stays close to the model's own, 1. The user can go further, and the voice stays clear.
RULES_SPEED = (0.92, 1.08)
USER_SPEED = (0.8, 1.2)


@dataclass(frozen=True)
class CatalogVoice:
    """How one voice sounds. The values are the closed lists above, which the interface writes in words."""

    id: SpeechVoice
    gender: VoiceGender
    energy: Energy
    warmth: Warmth
    tone: Tone
    age: VoiceAge


VOICES: Mapping[SpeechVoice, CatalogVoice] = MappingProxyType(
    {
        voice.id: voice
        for voice in (
            # Calm, slightly low, steady and composed.
            CatalogVoice("F1", "female", "calm", "neutral", "low", "mature"),
            # Bright, cheerful, playful and youthful.
            CatalogVoice("F2", "female", "lively", "warm", "bright", "young"),
            # Clear and professional, like an announcer.
            CatalogVoice("F3", "female", "steady", "cool", "medium", "adult"),
            # Crisp, confident and expressive.
            CatalogVoice("F4", "female", "lively", "cool", "medium", "adult"),
            # Kind, gentle, soft and soothing.
            CatalogVoice("F5", "female", "calm", "warm", "medium", "adult"),
            # Lively, upbeat and confident, with a standard tone.
            CatalogVoice("M1", "male", "lively", "neutral", "medium", "adult"),
            # Deep and robust, serious and grounded.
            CatalogVoice("M2", "male", "calm", "cool", "low", "mature"),
            # Polished, authoritative and trustworthy.
            CatalogVoice("M3", "male", "steady", "cool", "medium", "adult"),
            # Soft and neutral, gentle, youthful and friendly.
            CatalogVoice("M4", "male", "steady", "warm", "medium", "young"),
            # Warm, soft and soothing, like someone who tells a story.
            CatalogVoice("M5", "male", "calm", "warm", "medium", "mature"),
        )
    }
)


@dataclass(frozen=True)
class VoiceModel:
    """The model that speaks: its id in the model catalog, and one SHA-256 for all its files."""

    id: str
    sha256: str


VoiceChoice = Literal["rules", "user"]
"""Who gave a character its voice: the rules of lyrveil.voice.matching, when it first spoke, or the user."""


@dataclass(frozen=True)
class CharacterVoice:
    """The voice a character speaks with, and what the model is asked with: the same values at every message.

    `model` is the one the voice was chosen for. `version_no` counts the voices the character has had, from 1.
    """

    voice: SpeechVoice
    speed: float
    steps: int
    seed: int
    model: VoiceModel
    chosen_by: VoiceChoice
    version_no: int
    created_at: str


def voice_model(catalog: Catalog) -> VoiceModel:
    """Returns the speech profile of `catalog` that speaks. Its hash covers the name and the hash of every file, in the
    order of the names, so it changes when any of them does. The catalog's validation requires exactly one such
    profile."""
    profile = next(profile for profile in catalog.speech if profile.task == "speech")
    lines = sorted(f"{item.file} {item.sha256}" for item in profile.files)
    return VoiceModel(profile.id, hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest())
