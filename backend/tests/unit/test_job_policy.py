"""Tests of the job policy table, the retry delays, and the identifier and timestamp helpers the queue stores."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone

import pytest

from lyrveil.domain.identifiers import from_utc_text, new_id, to_utc_text
from lyrveil.jobs.policy import POLICIES, JobClass, JobKind, RequiredMode, policy_for


def test_every_kind_has_the_documented_priority_class_and_attempts() -> None:
    documented = {
        JobKind.CHAT_REPLY: (10, JobClass.FOREGROUND, 2),
        JobKind.CHAT_REGENERATE: (10, JobClass.FOREGROUND, 2),
        JobKind.CHARACTER_DRAFT: (20, JobClass.FOREGROUND, 2),
        JobKind.STORY_DRAFT: (20, JobClass.FOREGROUND, 2),
        JobKind.IMAGE_REQUEST: (30, JobClass.FOREGROUND, 2),
        JobKind.VISUAL_PROFILE_TRANSLATE: (40, JobClass.BACKGROUND, 2),
        JobKind.PROACTIVE_MESSAGE: (50, JobClass.SOFT, 2),
        JobKind.IMAGE_PROPOSAL: (60, JobClass.BACKGROUND, 1),
        JobKind.SUMMARY_CHECKPOINT: (70, JobClass.BACKGROUND, 3),
        JobKind.MEMORY_EXTRACTION: (80, JobClass.BACKGROUND, 3),
        JobKind.MEMORY_REEVALUATION: (80, JobClass.BACKGROUND, 3),
        JobKind.MAINTENANCE: (90, JobClass.BACKGROUND, 1),
        JobKind.VOICE_TRANSCRIPTION: (5, JobClass.FOREGROUND, 2),
        JobKind.VOICE_SYNTHESIS: (35, JobClass.FOREGROUND, 2),
    }
    found = {kind: (policy.priority, policy.job_class, policy.max_attempts) for kind, policy in POLICIES.items()}
    assert found == documented


def test_the_image_request_stage_decides_its_mode() -> None:
    policy = policy_for(JobKind.IMAGE_REQUEST)
    assert [(stage, policy.required_mode(stage)) for stage in policy.stages] == [
        ("prompt", RequiredMode.LLM),
        ("render", RequiredMode.IMAGE),
        ("persist", RequiredMode.NONE),
    ]
    with pytest.raises(KeyError):
        policy.required_mode("upload")


def test_retry_delays_follow_the_retry_table() -> None:
    assert policy_for(JobKind.CHAT_REPLY).retry_delay_s(1) == 5.0
    assert policy_for(JobKind.IMAGE_REQUEST).retry_delay_s(1) == 10.0
    extraction = policy_for(JobKind.MEMORY_EXTRACTION)
    assert [extraction.retry_delay_s(attempt) for attempt in (1, 2, 3, 4)] == [60.0, 300.0, 1800.0, 1800.0]
    assert policy_for(JobKind.IMAGE_PROPOSAL).retry_delay_s(1) == 0.0
    assert policy_for(JobKind.VOICE_TRANSCRIPTION).retry_delay_s(1) == 3.0
    assert policy_for(JobKind.VOICE_SYNTHESIS).retry_delay_s(1) == 3.0


def test_new_ids_are_uuid_version_7_in_creation_order(monkeypatch: pytest.MonkeyPatch) -> None:
    now = time.time_ns()
    made = [new_id() for _ in range(1000)]
    # One millisecond for them all, then a clock that goes back by an hour: the order holds.
    monkeypatch.setattr(time, "time_ns", lambda: now)
    made += [new_id() for _ in range(1000)]
    monkeypatch.setattr(time, "time_ns", lambda: now - 3_600 * 10**9)
    made += [new_id() for _ in range(1000)]
    assert len(set(made)) == len(made)
    assert made == sorted(made)
    assert {(uuid.UUID(made_id).version, uuid.UUID(made_id).variant) for made_id in made} == {(7, uuid.RFC_4122)}
    # The first 48 bits are the Unix time in milliseconds.
    assert 0 <= (uuid.UUID(made[0]).int >> 80) - now // 1_000_000 < 60_000


def test_ids_made_by_several_threads_are_all_different() -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        made = [made_id for batch in pool.map(lambda _: [new_id() for _ in range(500)], range(8)) for made_id in batch]
    assert len(set(made)) == 4000


def test_timestamps_are_utc_text_with_milliseconds_and_reject_naive_values() -> None:
    moment = datetime(2026, 11, 7, 11, 0, 0, 123456, tzinfo=timezone(timedelta(hours=1)))
    assert to_utc_text(moment) == "2026-11-07T10:00:00.123Z"
    assert from_utc_text("2026-11-07T10:00:00.123Z") == datetime(2026, 11, 7, 10, 0, 0, 123000, tzinfo=UTC)
    with pytest.raises(ValueError, match="aware"):
        to_utc_text(datetime(2026, 11, 7, 10, 0))
