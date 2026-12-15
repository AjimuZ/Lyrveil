"""ADR 0055: the prompts follow the text profile that the launch file names, read again for each job."""

from lyrveil.catalog import TextTemplate, current_template
from lyrveil.services.active_prompting import ActivePrompting
from lyrveil.services.chat_inference import ReplySettings, current_settings

TEMPLATES: dict[str, TextTemplate] = {"rocinante-x-12b": "mistral_v3_tekken", "custom-0123456789ab": "gemma4"}


def make(launch: dict[str, str] | None) -> tuple[ActivePrompting, list[str]]:
    looked_up: list[str] = []

    def template_of(profile_id: str) -> TextTemplate | None:
        looked_up.append(profile_id)
        return TEMPLATES.get(profile_id)

    return ActivePrompting(ReplySettings(), lambda: launch, template_of), looked_up


def test_the_template_is_the_one_of_the_profile_the_launch_file_names() -> None:
    launch = {"MODEL_PROFILE": "custom-0123456789ab"}
    prompting, looked_up = make(launch)
    assert prompting.template() == "gemma4"
    replies = prompting.replies()
    assert replies.template == "gemma4"
    # Only the template changes: the sampler values stay the base ones.
    assert replies.temperature == ReplySettings().temperature
    # A profile change, as Applica ora writes it, is read by the next job.
    launch["MODEL_PROFILE"] = "rocinante-x-12b"
    assert prompting.template() == "mistral_v3_tekken"
    assert prompting.replies() == ReplySettings()
    # Each profile is looked up once, not at every job.
    prompting.template()
    assert looked_up == ["custom-0123456789ab", "rocinante-x-12b"]


def test_a_missing_launch_file_or_an_unknown_profile_keeps_the_base_template() -> None:
    assert make(None)[0].template() == "mistral_v3_tekken"
    assert make({})[0].template() == "mistral_v3_tekken"
    assert make({"MODEL_PROFILE": "custom-ffffffffffff"})[0].template() == "mistral_v3_tekken"


def test_services_accept_a_fixed_value_or_a_source() -> None:
    assert current_template("chatml") == "chatml"
    assert current_template(lambda: "gemma4") == "gemma4"
    fixed = ReplySettings(max_length=300)
    assert current_settings(fixed) is fixed
    assert current_settings(lambda: fixed) is fixed
    assert current_settings(None) == ReplySettings()
