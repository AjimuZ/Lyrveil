"""The image settings of each style (ADR 0104): a source that follows the user's choice is asked for the profile and the
style of the picture, and a fixed value never draws the other style. And the sampler values of each prompt preset (ADR
0105): the anime ones are those of before, a photograph has its own in both passes, and a model that draws in one pass
has the ones of its card (T-MOD-08)."""

import json
from dataclasses import asdict
from typing import Any, get_args

import pytest

from lyrveil.catalog import ImagePreset, load_catalog
from lyrveil.domain.card import RenderStyle
from lyrveil.images.settings import DEFAULT_SETTINGS, PRESET_SETTINGS, ImageSettings, current_image_settings
from lyrveil.images.workflows import build_workflow
from unit.test_catalog import CATALOG_NAME, find


def sampler_values(settings: ImageSettings) -> dict[str, Any]:
    names = ("steps", "cfg", "sampler", "scheduler", "clip_skip", "refine_steps", "refine_denoise")
    return {name: getattr(settings, name) for name in names}


def test_a_callable_source_gets_the_profile_and_the_style_of_the_picture() -> None:
    asked: list[tuple[str | None, RenderStyle]] = []

    def source(profile_id: str | None, style: RenderStyle) -> ImageSettings:
        asked.append((profile_id, style))
        return DEFAULT_SETTINGS[style]

    assert current_image_settings(source, None, "anime").render_style == "anime"
    assert current_image_settings(source, "juggernaut-xl-ragnarok", "realistic").render_style == "realistic"
    assert asked == [(None, "anime"), ("juggernaut-xl-ragnarok", "realistic")]


def test_a_fixed_value_gives_way_to_the_defaults_of_the_other_style() -> None:
    fixed = ImageSettings(steps=20)
    assert current_image_settings(fixed, None, "anime") is fixed
    assert current_image_settings(fixed, None, "realistic") == DEFAULT_SETTINGS["realistic"]


def test_every_preset_has_its_documented_sampler_values() -> None:
    assert set(PRESET_SETTINGS) == set(get_args(ImagePreset))
    assert all(settings.preset == preset for preset, settings in PRESET_SETTINGS.items())
    anime = {
        "steps": 28,
        "cfg": 5.5,
        "sampler": "euler_ancestral",
        "scheduler": "normal",
        "clip_skip": 2,
        "refine_steps": 14,
        "refine_denoise": 0.45,
    }
    assert sampler_values(PRESET_SETTINGS["noobai"]) == sampler_values(PRESET_SETTINGS["illustrious"]) == anime
    assert sampler_values(PRESET_SETTINGS["photo"]) == {
        "steps": 30,
        "cfg": 5.0,
        "sampler": "dpmpp_2m_sde",
        "scheduler": "karras",
        "clip_skip": 2,
        "refine_steps": 15,
        "refine_denoise": 0.33,
    }
    anima = PRESET_SETTINGS["anima"]
    assert (anima.steps, anima.cfg, anima.sampler, anima.scheduler) == (30, 4.5, "euler", "simple")
    moss = PRESET_SETTINGS["moss"]
    assert (moss.steps, moss.cfg, moss.sampler, moss.scheduler) == (30, 3.0, "euler", "simple")


def test_a_checkpoint_draws_both_passes_with_the_values_of_its_preset() -> None:
    settings = ImageSettings.for_checkpoint("custom-1", "mine.safetensors", "ab" * 32, preset="photo", quality="rapida")
    assert (settings.profile_id, settings.checkpoint_file, settings.checkpoint_sha256, settings.quality) == (
        "custom-1",
        "mine.safetensors",
        "ab" * 32,
        "rapida",
    )
    assert sampler_values(settings) == sampler_values(PRESET_SETTINGS["photo"])
    spec = settings.workflow_spec(quality="alta", aspect="portrait", positive="photograph", negative="child", seed=7)
    graph = build_workflow(spec)
    first, second = graph["6"]["inputs"], graph["11"]["inputs"]
    assert graph["1"]["inputs"]["ckpt_name"] == "mine.safetensors"
    assert (first["steps"], first["cfg"]) == (30, 5.0)
    assert (first["sampler_name"], first["scheduler"]) == ("dpmpp_2m_sde", "karras")
    assert (second["steps"], second["cfg"], second["denoise"]) == (15, 5.0, 0.33)


@pytest.mark.parametrize(
    ("profile_id", "architecture", "style", "files"),
    [
        (
            "anima-aesthetic-v1.1",
            "anima",
            "anime",
            ["anima-aesthetic-v1.1.safetensors", "qwen_3_06b_base.safetensors", "qwen_image_vae.safetensors"],
        ),
        (
            "juggernaut-moss-v1",
            "moss_image",
            "realistic",
            [
                "juggernaut_moss_v1_int8_convrot.safetensors",
                "qwen3.5_9b_w4a8_gptq.safetensors",
                "flux2-vae_small.safetensors",
            ],
        ),
    ],
)
def test_a_profile_with_several_files_draws_in_one_pass_with_each_of_them(
    profile_id: str, architecture: str, style: str, files: list[str]
) -> None:
    catalog = load_catalog(find("config", CATALOG_NAME))
    profile = next(profile for profile in catalog.image if profile.id == profile_id)
    settings = ImageSettings.for_profile(profile, "rapida")
    assert (settings.architecture, settings.render_style, settings.quality) == (architecture, style, "rapida")
    spec = settings.workflow_spec(quality="alta", aspect="tall", positive="1girl", negative="child", seed=7)
    graph = build_workflow(spec)
    assert [graph["1"]["inputs"]["unet_name"], graph["2"]["inputs"]["clip_name"], graph["3"]["inputs"]["vae_name"]] == [
        f"{profile_id}/{file}" for file in files
    ]
    assert [node["class_type"] for node in graph.values()].count("KSampler") == 1
    # A job keeps the settings it started with in its payload, and reads them again at each stage.
    assert ImageSettings(**json.loads(json.dumps(asdict(settings)))) == settings


def test_the_settings_of_a_job_from_before_the_other_models_are_those_of_a_checkpoint() -> None:
    stored = asdict(ImageSettings())
    del stored["text_encoder_file"], stored["vae_file"]
    assert ImageSettings(**stored) == ImageSettings()
