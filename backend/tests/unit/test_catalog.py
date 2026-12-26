"""Tests the model catalog file and its validator (T-MOD-01, T-MOD-11 for the vision profile): the shipped file,
docs/models.md and every refusal."""

import copy
import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from lyrveil.catalog import CatalogError, Tier, custom_sampler_preset, load_catalog, parse_catalog, stored_files
from lyrveil.domain.card import RenderStyle
from lyrveil.images.settings import DEFAULT_SETTINGS, ImageSettings
from lyrveil.tools import models as models_tool

CATALOG_NAME = "model-catalog.json"
MODELS_PAGE = "models.md"


def find(folder: str, name: str) -> Path:
    """Returns the file in the repository's folder or, in the test image, in /app/<folder>."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[3] / folder / name, here.parents[2] / folder / name):
        if candidate.is_file():
            return candidate
    raise AssertionError(f"{name} is in neither candidate {folder} folder")


@pytest.fixture(name="document")
def document_fixture() -> dict[str, Any]:
    """A fresh decoded copy of the shipped catalog, for a test to break one rule in."""
    decoded: dict[str, Any] = json.loads(find("config", CATALOG_NAME).read_text(encoding="utf-8"))
    return copy.deepcopy(decoded)


def refused(document: dict[str, Any], fragment: str) -> None:
    with pytest.raises(CatalogError) as raised:
        parse_catalog(document)
    assert fragment in str(raised.value)


REVISION = "d1c082be9cf3c8a514acf63b8761f4b41935842e"


def split_profile(document: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """Adds an image profile with one file for each role to `document` and returns its entry."""
    entry: dict[str, Any] = {
        "id": "split-model",
        "display_name": "Split model",
        "license": "Apache-2.0",
        "license_url": "https://example.org/license",
        "files": [
            {
                "role": role,
                "file": name,
                "url": f"https://huggingface.co/owner/repo/resolve/{REVISION}/split_files/{role}/{name}",
                "bytes": size,
                "sha256": digit * 64,
            }
            for role, name, size, digit in (
                ("diffusion_model", "model-fp8.safetensors", 3000, "a"),
                ("text_encoder", "encoder.safetensors", 2000, "b"),
                ("vae", "vae.safetensors", 100, "c"),
            )
        ],
        "architecture": "anima",
        "prediction": "flow",
        "defaults": "anima",
        **fields,
    }
    document["image"].append(entry)
    return entry


def test_the_shipped_catalog_validates() -> None:
    catalog = load_catalog(find("config", CATALOG_NAME))
    assert [profile.id for profile in catalog.text] == ["rocinante-x-12b", "rocinante-12b-v1.1"]
    assert [(profile.id, profile.style) for profile in catalog.image] == [
        ("noobai-xl-1.1", "anime"),
        ("juggernaut-xl-ragnarok", "realistic"),
        ("anima-aesthetic-v1.1", "anime"),
        ("juggernaut-moss-v1", "realistic"),
    ]
    assert [(profile.id, profile.task) for profile in catalog.speech] == [
        ("cohere-transcribe-2.0-nano", "transcription"),
        ("supertonic-3", "speech"),
    ]
    assert [profile.id for profile in catalog.vision] == ["wd-swinv2-tagger-v3"]


def test_tier_defaults_follow_adr_0045_and_adr_0051() -> None:
    catalog = load_catalog(find("config", CATALOG_NAME))
    assert catalog.default_text("target").id == "rocinante-x-12b"
    assert catalog.default_text("reduced").id == "rocinante-x-12b"
    assert catalog.default_image("target").id == "noobai-xl-1.1"
    assert catalog.default_image("reduced").id == "noobai-xl-1.1"


def test_the_realistic_default_is_the_same_on_every_tier_and_setup_never_downloads_it() -> None:
    catalog = load_catalog(find("config", CATALOG_NAME))
    assert catalog.default_image("target", "realistic").id == "juggernaut-xl-ragnarok"
    assert catalog.default_image("reduced", "realistic").id == "juggernaut-xl-ragnarok"
    assert [profile.default_tiers for profile in catalog.image if profile.style == "realistic"] == [[], []]


@pytest.mark.parametrize("style", ["anime", "realistic"])
@pytest.mark.parametrize("tier", ["target", "reduced"])
def test_the_default_settings_are_those_of_the_default_image_profile_of_the_style(
    tier: Tier, style: RenderStyle
) -> None:
    # The Forgia portrait, and a worker without a catalog, draw with DEFAULT_SETTINGS, so they must match the catalog.
    default = ImageSettings.for_profile(load_catalog(find("config", CATALOG_NAME)).default_image(tier, style))
    assert replace(DEFAULT_SETTINGS[style], checkpoint_sha256=default.checkpoint_sha256) == default
    assert DEFAULT_SETTINGS["anime"] == ImageSettings()


def test_the_default_profile_runs_the_gpu3_launch_values() -> None:
    profile = load_catalog(find("config", CATALOG_NAME)).default_text("target")
    # docs/verification/2026-11-25-gpu-tuning.md, The decisions: level A, context 12288, batch 512, no mmap, f16.
    assert (profile.context_size, profile.batch_size, profile.use_mmap, profile.kv_quant) == (12288, 512, False, "f16")
    assert (profile.template, profile.sampler, profile.moe) == ("mistral_v3_tekken", "nemo", False)


def documented_rows(section_title: str) -> dict[str, dict[str, str]]:
    """Returns the rows of the first table under `## <section_title>` of docs/models.md by profile identifier.

    Each value maps `file`, `repo`, `revision`, `bytes` and `sha256` to the text of the row.
    """
    page = find("docs", MODELS_PAGE).read_text(encoding="utf-8")
    section = page.split(f"## {section_title}\n", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, dict[str, str]] = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        match = re.match(r"^`([a-z0-9.-]+)`$", cells[0]) if cells else None
        source = re.match(r"^`([^`]+)` at `([0-9a-f]{40})`$", cells[2]) if len(cells) > 5 else None
        if match and source and re.match(r"^`[^`]+`$", cells[1]):
            rows[match[1]] = {
                "file": cells[1].strip("`"),
                "repo": source[1],
                "revision": source[2],
                "bytes": cells[3].replace(",", ""),
                "sha256": cells[4].strip("`"),
            }
    return rows


@pytest.mark.parametrize(("title", "kind"), [("Text profiles", "text"), ("Image profiles", "image")])
def test_every_pin_equals_the_documented_table(title: str, kind: str) -> None:
    catalog = load_catalog(find("config", CATALOG_NAME))
    documented = documented_rows(title)
    # The image profiles with several files have a table of their own.
    profiles = {profile.id: profile for profile in getattr(catalog, kind) if profile.file is not None}
    assert documented.keys() == profiles.keys()
    for name, expected in documented.items():
        profile = profiles[name]
        assert profile.file == expected["file"], name
        assert profile.url == (
            f"https://huggingface.co/{expected['repo']}/resolve/{expected['revision']}/{expected['file']}"
        ), name
        assert str(profile.bytes) == expected["bytes"], name
        assert profile.sha256 == expected["sha256"], name


def test_every_file_of_a_split_image_profile_equals_the_documented_table() -> None:
    page = find("docs", MODELS_PAGE).read_text(encoding="utf-8")
    section = page.split("### Image profiles with several files\n", 1)[1].split("\n## ", 1)[0]
    # The rows "| `<profile>` | `<role>` | `<path in repository>` | `<repo>` at `<revision>` | <bytes> | `<hash>` |".
    rows = re.findall(
        r"^\| `([^`]+)` \| `([^`]+)` \| `([^`]+)` \| `([^`]+)` at `([0-9a-f]{40})` \| ([\d,]+) \| `([0-9a-f]{64})` \|$",
        section,
        re.MULTILINE,
    )
    assert [
        (profile, role, f"https://huggingface.co/{repo}/resolve/{revision}/{path}", int(size.replace(",", "")), digest)
        for profile, role, path, repo, revision, size, digest in rows
    ] == [
        (profile.id, item.role, item.url, item.bytes, item.sha256)
        for profile in load_catalog(find("config", CATALOG_NAME)).image
        for item in profile.files or []
    ]


@pytest.mark.parametrize(("title", "kind"), [("Speech profiles", "speech"), ("Vision profile", "vision")])
def test_every_file_of_an_optional_profile_equals_the_documented_table(title: str, kind: str) -> None:
    page = find("docs", MODELS_PAGE).read_text(encoding="utf-8")
    section = page.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]
    # The rows "| `<profile>` | `<file>` | `<repo>` at `<revision>` | <bytes> | `<sha256>` |".
    rows = re.findall(
        r"^\| `([^`]+)` \| `([^`]+)` \| `([^`]+)` at `([0-9a-f]{40})` \| ([\d,]+) \| `([0-9a-f]{64})` \|$",
        section,
        re.MULTILINE,
    )
    documented = [
        (profile, file, f"https://huggingface.co/{repo}/resolve/{revision}/{file}", int(size.replace(",", "")), digest)
        for profile, file, repo, revision, size, digest in rows
    ]
    profiles = getattr(load_catalog(find("config", CATALOG_NAME)), kind)
    assert documented == [
        (profile.id, item.file, item.url, item.bytes, item.sha256) for profile in profiles for item in profile.files
    ]
    for profile in profiles:
        assert profile.license_url in section, profile.id


def test_the_speech_profiles_link_the_license_of_the_original_model() -> None:
    # The voice files are a conversion; its folder carries another license text, so the model's own one is linked.
    licenses = {profile.id: profile for profile in load_catalog(find("config", CATALOG_NAME)).speech}
    assert licenses["cohere-transcribe-2.0-nano"].license == "Apache-2.0"
    assert licenses["supertonic-3"].license == "BigScience Open RAIL-M"
    assert licenses["supertonic-3"].license_url.startswith("https://huggingface.co/Supertone/supertonic-3/blob/")


@pytest.mark.parametrize("name", ["voice.pt", "../voice.bin", "voice", ".bin", "a b.onnx", "voice.safetensors"])
def test_invalid_speech_file_names_are_refused(document: dict[str, Any], name: str) -> None:
    document["speech"][1]["files"][0]["file"] = name
    refused(document, "speech.1.files.0")


def test_a_speech_file_at_a_moving_revision_is_refused(document: dict[str, Any]) -> None:
    item = document["speech"][1]["files"][0]
    item["url"] = f"https://huggingface.co/Supertone/supertonic-3/resolve/main/{item['file']}"
    refused(document, "speech.1.files.0")


def test_a_speech_profile_has_a_known_task_and_distinct_files(document: dict[str, Any]) -> None:
    broken = copy.deepcopy(document)
    broken["speech"][0]["task"] = "cloning"
    refused(broken, "speech.0.task")
    broken = copy.deepcopy(document)
    broken["speech"][1]["files"].append(broken["speech"][1]["files"][0])
    refused(broken, "files must have distinct names")
    document["speech"][1]["files"] = []
    refused(document, "speech.1.files")


def test_each_speech_task_has_exactly_one_profile(document: dict[str, Any]) -> None:
    second = copy.deepcopy(document["speech"][0])
    second["id"] = "another-transcriber"
    refused(
        {**document, "speech": [*document["speech"], second]},
        "the speech list needs exactly one transcription profile, found 2",
    )
    refused({**document, "speech": document["speech"][:1]}, "the speech list needs exactly one speech profile, found 0")
    refused({key: value for key, value in document.items() if key != "speech"}, "speech")


def test_a_speech_profile_cannot_claim_a_tier(document: dict[str, Any]) -> None:
    # It is optional, so no tier downloads it without being asked.
    document["speech"][0]["default_tiers"] = ["target"]
    refused(document, "speech.0.default_tiers")


def test_a_speech_identifier_cannot_repeat_a_text_one(document: dict[str, Any]) -> None:
    document["speech"][0]["id"] = document["text"][0]["id"]
    refused(document, "identifiers must be unique")


def test_the_vision_profile_is_one_pinned_file_in_a_folder_of_its_own() -> None:
    """T-MOD-11: what the user downloads is the file whose license and hash were checked."""
    (profile,) = load_catalog(find("config", CATALOG_NAME)).vision
    assert (profile.display_name, profile.license) == ("WD SwinV2 Tagger v3", "Apache-2.0")
    assert profile.license_url == "https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3"
    assert profile.files[0].url == (
        "https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3/resolve/627aef95638667ddcaa3ac8ae625e88ea5b02f51"
        "/model.onnx"
    )
    assert [(item.path, item.bytes, item.sha256) for item in stored_files(profile)] == [
        (
            "vision/wd-swinv2-tagger-v3/model.onnx",
            467460978,
            "e6774bff34d43bd49f75a47db4ef217dce701c9847b546523eb85ff6dbba1db1",
        )
    ]


def test_the_catalog_has_exactly_one_vision_profile(document: dict[str, Any]) -> None:
    second = {**document["vision"][0], "id": "another-reader"}
    refused({**document, "vision": [*document["vision"], second]}, "the vision list needs exactly one profile, found 2")
    refused({**document, "vision": []}, "the vision list needs exactly one profile, found 0")
    refused({key: value for key, value in document.items() if key != "vision"}, "vision: Field required")


def test_the_vision_profile_has_exactly_one_file(document: dict[str, Any]) -> None:
    broken = copy.deepcopy(document)
    broken["vision"][0]["files"] *= 2
    refused(broken, "vision.0.files")
    document["vision"][0]["files"] = []
    refused(document, "vision.0.files")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("file", "../model.onnx"),
        ("file", "model.safetensors"),
        ("file", "model.pt"),
        ("file", ".onnx"),
        ("file", "other.onnx"),
        ("url", "https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3/resolve/main/model.onnx"),
        ("bytes", 0),
        ("sha256", "ab"),
    ],
)
def test_an_invalid_file_of_the_vision_profile_is_refused(document: dict[str, Any], field: str, value: object) -> None:
    document["vision"][0]["files"][0][field] = value
    refused(document, "vision.0.files.0")


@pytest.mark.parametrize(
    ("field", "value"),
    [("default_tiers", ["target"]), ("min_tier", "reduced"), ("task", "transcription"), ("realistic_default", True)],
)
def test_the_vision_profile_claims_no_tier_and_no_task(document: dict[str, Any], field: str, value: object) -> None:
    # It is optional and runs on every machine, so nothing downloads it without being asked.
    document["vision"][0][field] = value
    refused(document, f"vision.0.{field}")


def test_the_vision_identifier_cannot_repeat_a_speech_one(document: dict[str, Any]) -> None:
    document["vision"][0]["id"] = document["speech"][0]["id"]
    refused(document, "identifiers must be unique")


def test_documented_tiers_and_templates_match_the_catalog() -> None:
    page = find("docs", MODELS_PAGE).read_text(encoding="utf-8")
    catalog = load_catalog(find("config", CATALOG_NAME))
    for profile in catalog.text:
        row = next(line for line in page.splitlines() if line.startswith(f"| `{profile.id}` | `{profile.file}`"))
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert cells[6] == f"`{profile.template}`", profile.id
        assert cells[7].lower() == profile.min_tier, profile.id


def test_the_shipped_levers_are_off_and_no_profile_has_evidence_yet() -> None:
    catalog = load_catalog(find("config", CATALOG_NAME))
    for profile in catalog.text:
        assert (profile.swa_padding, profile.smart_cache, profile.quality_evidence) == (0, 0, None), profile.id


@pytest.mark.parametrize("identifier", ["Gemma", "a", "-start", "has space", "x" * 49, "under_score", ""])
def test_invalid_identifiers_are_refused(document: dict[str, Any], identifier: str) -> None:
    document["text"][0]["id"] = identifier
    refused(document, "text.0.id")


def test_repeated_identifiers_are_refused(document: dict[str, Any]) -> None:
    document["image"][0]["id"] = document["text"][0]["id"]
    refused(document, "identifiers must be unique")


@pytest.mark.parametrize(
    "revision", ["main", "refs/pr/1", "v1.0", "d1c082be", "D1C082BE9CF3C8A514ACF63B8761F4B41935842E"]
)
def test_moving_revisions_are_refused(document: dict[str, Any], revision: str) -> None:
    profile = document["text"][0]
    profile["url"] = f"https://huggingface.co/bartowski/Some-Model-GGUF/resolve/{revision}/{profile['file']}"
    refused(document, "text.0")


@pytest.mark.parametrize(
    "url",
    [
        "http://huggingface.co/o/r/resolve/{rev}/{file}",
        "https://example.com/o/r/resolve/{rev}/{file}",
        "https://huggingface.co/o/r/blob/{rev}/{file}",
        "https://huggingface.co/../r/resolve/{rev}/{file}",
        "https://huggingface.co/o/r/resolve/{rev}/other.gguf",
    ],
)
def test_urls_off_the_pinned_pattern_are_refused(document: dict[str, Any], url: str) -> None:
    profile = document["text"][0]
    profile["url"] = url.format(rev="d1c082be9cf3c8a514acf63b8761f4b41935842e", file=profile["file"])
    refused(document, "text.0")


@pytest.mark.parametrize("name", ["model.bin", "../model.gguf", "model.safetensors", "a b.gguf", ".gguf"])
def test_invalid_file_names_are_refused(document: dict[str, Any], name: str) -> None:
    document["text"][0]["file"] = name
    refused(document, "text.0")


def test_a_checkpoint_needs_the_safetensors_extension(document: dict[str, Any]) -> None:
    image = document["image"][0]
    image["file"] = "NoobAI-XL-v1.1.gguf"
    image["url"] = image["url"].replace(".safetensors", ".gguf")
    refused(document, "image.0")


def test_an_image_profile_can_have_a_file_for_each_role(document: dict[str, Any]) -> None:
    split_profile(document)
    profile = parse_catalog(document).image[-1]
    assert (profile.file, profile.bytes, profile.sha256, profile.runs_on) == (None, None, None, ("reduced", "target"))
    assert [(item.path, item.bytes, item.sha256[0]) for item in stored_files(profile)] == [
        ("image/diffusion_models/split-model/model-fp8.safetensors", 3000, "a"),
        ("image/text_encoders/split-model/encoder.safetensors", 2000, "b"),
        ("image/vae/split-model/vae.safetensors", 100, "c"),
    ]


def test_the_settings_name_each_file_of_a_split_image_profile_as_the_image_runtime_does(
    document: dict[str, Any],
) -> None:
    # The folder of the profile, under the folder of the role that compose.yaml mounts in the image runtime.
    split_profile(document)
    settings = ImageSettings.for_profile(parse_catalog(document).image[-1])
    assert (settings.checkpoint_file, settings.text_encoder_file, settings.vae_file) == (
        "split-model/model-fp8.safetensors",
        "split-model/encoder.safetensors",
        "split-model/vae.safetensors",
    )
    assert settings.checkpoint_sha256 == "a" * 64


@pytest.mark.parametrize(
    ("fields", "fragment"),
    [
        ({"defaults": "noobai"}, "defaults noobai needs the architecture sdxl, not anima"),
        ({"architecture": "sdxl"}, "defaults anima needs the architecture anima, not sdxl"),
        ({"architecture": "sdxl", "defaults": "noobai"}, "the architecture sdxl needs one file"),
        ({"prediction": "epsilon"}, "the architecture anima has no graph for the prediction epsilon"),
        ({"architecture": "flux"}, "architecture: Input should be"),
    ],
)
def test_a_split_image_profile_that_no_graph_draws_is_refused(
    document: dict[str, Any], fields: dict[str, Any], fragment: str
) -> None:
    split_profile(document, **fields)
    refused(document, fragment)


def test_a_checkpoint_that_no_graph_draws_is_refused(document: dict[str, Any]) -> None:
    broken = copy.deepcopy(document)
    broken["image"][0]["prediction"] = "flow"
    refused(broken, "the architecture sdxl has no graph for the prediction flow")
    document["image"][0].update(architecture="anima", prediction="flow", defaults="anima")
    refused(document, "the architecture anima needs files")


def test_an_image_profile_has_a_checkpoint_or_files_never_both_nor_half(document: dict[str, Any]) -> None:
    broken = copy.deepcopy(document)
    broken["image"][0]["files"] = split_profile(broken)["files"]
    refused(broken, "a profile with files has no file of its own")
    broken = copy.deepcopy(document)
    del broken["image"][0]["sha256"]
    refused(broken, "a profile needs file, url, bytes and sha256, or files")
    # A text model is one GGUF.
    broken = copy.deepcopy(document)
    broken["text"][0]["files"] = split_profile(broken)["files"]
    refused(broken, "text.0.files")


@pytest.mark.parametrize("roles", [[], ["vae"], ["diffusion_model", "text_encoder", "vae", "vae"]])
def test_a_split_image_profile_has_each_role_once(document: dict[str, Any], roles: list[str]) -> None:
    entry = split_profile(document)
    by_role = {item["role"]: item for item in entry["files"]}
    entry["files"] = [by_role[role] for role in roles]
    refused(document, "files must hold exactly one file for each of diffusion_model, text_encoder, vae")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "lora"),
        ("file", "../vae.safetensors"),
        ("file", "vae.ckpt"),
        ("file", ".vae.safetensors"),
        ("bytes", 0),
        ("sha256", "ab"),
        ("url", "https://huggingface.co/owner/repo/resolve/main/vae.safetensors"),
        ("url", f"https://huggingface.co/owner/repo/resolve/{REVISION}/other.safetensors"),
        ("url", f"https://huggingface.co/owner/repo/resolve/{REVISION}/../vae.safetensors"),
        ("url", f"https://huggingface.co/owner/repo/resolve/{REVISION}/a//vae.safetensors"),
    ],
)
def test_an_invalid_file_of_a_split_image_profile_is_refused(
    document: dict[str, Any], field: str, value: object
) -> None:
    split_profile(document)["files"][2][field] = value
    refused(document, f"image.{len(document['image']) - 1}.files.2")


def test_the_download_tool_and_the_backend_look_for_the_same_files(document: dict[str, Any], tmp_path: Path) -> None:
    # Both read the catalog by themselves, because the tool imports the standard library only.
    split_profile(document)
    path = tmp_path / CATALOG_NAME
    path.write_text(json.dumps(document), encoding="utf-8")
    catalog = parse_catalog(document)
    assert {
        profile.id: [(item.path, item.bytes, item.sha256) for item in stored_files(profile)]
        for profile in catalog.profiles
    } == {
        profile.id: [(item.relative_path, item.size, item.sha256) for item in profile.files]
        for profile in models_tool.load_catalog(path)
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [("bytes", 0), ("bytes", "1"), ("bytes", True), ("sha256", "A" * 64), ("sha256", "ab")],
)
def test_invalid_size_and_hash_are_refused(document: dict[str, Any], field: str, value: object) -> None:
    document["text"][0][field] = value
    refused(document, f"text.0.{field}")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("template", "alpaca"),
        ("sampler", "creative"),
        # The preset of the Gemma 4 profiles, which ADR 0045 removed.
        ("sampler", "gemma4"),
        ("kv_quant", "q4_0"),
        ("context_size", 1000),
    ],
)
def test_unknown_templates_and_presets_are_refused(document: dict[str, Any], field: str, value: object) -> None:
    document["text"][0][field] = value
    refused(document, f"text.0.{field}")


def test_an_unknown_image_preset_is_refused(document: dict[str, Any]) -> None:
    document["image"][0]["defaults"] = "photoreal"
    refused(document, "image.0.defaults")


def test_an_unknown_prediction_is_refused(document: dict[str, Any]) -> None:
    document["image"][0]["prediction"] = "v_prediction"
    refused(document, "image.0.prediction")


@pytest.mark.parametrize("value", [1, 512, 3072, "0", None, True])
def test_invalid_swa_padding_is_refused(document: dict[str, Any], value: object) -> None:
    document["text"][0]["swa_padding"] = value
    refused(document, "text.0.swa_padding")


@pytest.mark.parametrize("padding", [1024, 2048])
def test_swa_padding_is_allowed_for_gemma4_only(document: dict[str, Any], padding: int) -> None:
    # No shipped profile is of the `gemma4` family since ADR 0045, so one is made from the first.
    document["text"][0]["template"] = "gemma4"
    document["text"][0]["swa_padding"] = padding
    assert parse_catalog(document).text[0].swa_padding == padding
    document["text"][1]["swa_padding"] = padding
    refused(document, "swa_padding above 0 is allowed only for a gemma4 profile")


@pytest.mark.parametrize("value", [1, 3, 5, "2", None])
def test_invalid_smart_cache_is_refused(document: dict[str, Any], value: object) -> None:
    document["text"][0]["smart_cache"] = value
    refused(document, "text.0.smart_cache")


def test_smart_cache_is_allowed_on_a_target_tier_profile_only(document: dict[str, Any]) -> None:
    # The second profile is the default of no tier, so it can need the target tier.
    document["text"][1]["min_tier"] = "target"
    document["text"][1]["smart_cache"] = 2
    assert parse_catalog(document).text[1].smart_cache == 2
    document["text"][0]["smart_cache"] = 2
    refused(document, "smart_cache 2 is allowed only for a target-tier profile")


def test_a_text_profile_without_a_minimum_tier_is_not_a_target_profile(document: dict[str, Any]) -> None:
    del document["text"][1]["min_tier"]
    document["text"][1]["smart_cache"] = 2
    refused(document, "smart_cache 2 is allowed only for a target-tier profile")


@pytest.mark.parametrize(
    "evidence",
    [
        "docs/verification/2026-11-20-italian-quality.md",
        "docs/verification/rocinante/summary.md",
    ],
)
def test_quality_evidence_under_docs_verification_is_accepted(document: dict[str, Any], evidence: str) -> None:
    document["text"][0]["quality_evidence"] = evidence
    assert parse_catalog(document).text[0].quality_evidence == evidence


@pytest.mark.parametrize(
    "evidence",
    [
        "",
        "docs/verification/",
        "docs/verification",
        "docs/verification/../secrets.md",
        "docs/verification/a/../../../etc/passwd.md",
        "docs/other/result.md",
        "/docs/verification/result.md",
        "docs\\verification\\result.md",
        "docs/verification/result.txt",
        "verification/result.md",
        "https://example.com/docs/verification/result.md",
        5,
    ],
)
def test_quality_evidence_elsewhere_is_refused(document: dict[str, Any], evidence: object) -> None:
    document["text"][0]["quality_evidence"] = evidence
    refused(document, "text.0.quality_evidence")


def test_a_missing_quality_evidence_field_is_refused(document: dict[str, Any]) -> None:
    del document["text"][0]["quality_evidence"]
    refused(document, "text.0.quality_evidence")


def test_two_defaults_for_one_tier_are_refused(document: dict[str, Any]) -> None:
    document["text"][1]["default_tiers"] = ["target"]
    refused(document, "the target tier needs exactly one default text profile, found 2")


def test_two_default_images_for_one_tier_are_refused(document: dict[str, Any]) -> None:
    document["image"].append({**document["image"][0], "id": "another-anime", "default_tiers": ["reduced"]})
    refused(document, "the reduced tier needs exactly one default image profile, found 2")


def test_a_realistic_profile_cannot_claim_a_tier(document: dict[str, Any]) -> None:
    # Setup downloads the default of the tier, and a realistic model comes only when the user asks for it.
    document["image"][1]["default_tiers"] = ["reduced"]
    refused(document, "a realistic profile must list no default tier")


def test_an_anime_profile_cannot_be_the_realistic_default(document: dict[str, Any]) -> None:
    document["image"][0]["realistic_default"] = True
    refused(document, "realistic_default is allowed only for a realistic profile")


def test_the_image_list_has_exactly_one_realistic_default(document: dict[str, Any]) -> None:
    second = {**document["image"][1], "id": "another-photo"}
    refused(
        {**document, "image": [*document["image"], second]},
        "exactly one realistic default profile, found 2: juggernaut-xl-ragnarok, another-photo",
    )
    del document["image"][1]["realistic_default"]
    refused(document, "exactly one realistic default profile, found 0")


def test_a_tier_without_a_default_is_refused(document: dict[str, Any]) -> None:
    document["text"][0]["default_tiers"] = ["target"]
    refused(document, "the reduced tier needs exactly one default text profile, found 0")


def test_a_default_above_its_minimum_tier_is_refused(document: dict[str, Any]) -> None:
    document["text"][0]["min_tier"] = "target"
    refused(document, "rocinante-x-12b is the reduced default but needs the target tier")


def test_default_tiers_must_be_known_and_distinct(document: dict[str, Any]) -> None:
    document["image"][0]["default_tiers"] = ["reduced", "reduced", "target"]
    refused(document, "image.0.default_tiers")
    document["image"][0]["default_tiers"] = ["reduced", "target", "huge"]
    refused(document, "image.0.default_tiers")


def test_preferred_vram_below_the_requirement_is_refused(document: dict[str, Any]) -> None:
    document["text"][0]["vram_preferred_mib"] = document["text"][0]["vram_required_mib"] - 1
    refused(document, "vram_preferred_mib must not be below vram_required_mib")


def test_unknown_and_missing_fields_are_refused(document: dict[str, Any]) -> None:
    document["text"][0]["temperature"] = 5
    refused(document, "text.0.temperature")
    del document["text"][0]["temperature"]
    del document["text"][0]["batch_size"]
    refused(document, "text.0.batch_size")


def test_the_schema_version_and_top_level_shape_are_checked(document: dict[str, Any]) -> None:
    document["schema_version"] = 2
    refused(document, "schema_version")
    with pytest.raises(CatalogError):
        parse_catalog([])


def test_every_problem_is_listed_at_once(document: dict[str, Any]) -> None:
    document["text"][0]["swa_padding"] = 7
    document["text"][1]["smart_cache"] = 9
    with pytest.raises(CatalogError) as raised:
        parse_catalog(document)
    assert "text.0.swa_padding" in str(raised.value)
    assert "text.1.smart_cache" in str(raised.value)


def test_a_missing_or_malformed_file_raises_catalog_error(tmp_path: Path) -> None:
    with pytest.raises(CatalogError, match="could not be read"):
        load_catalog(tmp_path / "absent.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    with pytest.raises(CatalogError, match="not valid JSON"):
        load_catalog(broken)


@pytest.mark.parametrize("template", ["gemma4", "mistral_v3_tekken", "chatml"])
def test_custom_profiles_get_the_generic_preset(template: str) -> None:
    assert custom_sampler_preset(template) == "generic"  # type: ignore[arg-type]


def test_the_generic_preset_is_a_valid_catalog_value(document: dict[str, Any]) -> None:
    document["text"][1]["sampler"] = "generic"
    assert parse_catalog(document).text[1].sampler == "generic"
