"""ADR 0055 and T-MSG-18: the prompts follow the model that the text runtime has loaded, asked again before each text
stage, and the launch file only when the runtime cannot tell."""

from collections.abc import AsyncIterator

import pytest

from lyrveil.catalog import TextTemplate, current_template
from lyrveil.ports.text_runtime import RuntimeUnavailableError, TextChunk, TextRequest, TextRuntimeInfo
from lyrveil.prompts.formatter import formatter_for
from lyrveil.services.active_prompting import ActivePrompting
from lyrveil.services.chat_inference import ReplySettings, current_settings

PROFILES: dict[str, TextTemplate] = {"rocinante-x-12b": "mistral_v3_tekken", "custom-0123456789ab": "gemma4"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Runtime:
    """A TextRuntime that reports `model` as loaded, or does not answer when it is None."""

    def __init__(self, model: str | None) -> None:
        self.model = model

    async def count_tokens(self, text: str, *, special: bool = False) -> int:
        return len(text.split())

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        yield TextChunk("", "stop", "")

    async def generate(self, request: TextRequest) -> str:
        return ""

    async def abort(self, genkey: str) -> bool:
        return True

    async def info(self) -> TextRuntimeInfo:
        if self.model is None:
            raise RuntimeUnavailableError("the runtime is stopped")
        return TextRuntimeInfo(model=self.model, version="1.124.2", max_context_length=8192)


class Models:
    """The registered models, whose templates may change, and the launch file."""

    def __init__(self, launch: dict[str, str] | None) -> None:
        self.launch = launch
        self.templates: dict[str, TextTemplate] = {"Rocinante-X": "mistral_v3_tekken", "my-gemma": "gemma4"}

    def prompting(self) -> ActivePrompting:
        return ActivePrompting(
            ReplySettings(), lambda: self.launch, PROFILES.get, lambda name: self.templates.get(name)
        )


@pytest.mark.anyio
async def test_a_model_chosen_and_not_loaded_yet_does_not_change_the_format() -> None:
    models = Models({"MODEL_PROFILE": "rocinante-x-12b"})
    prompting, runtime = models.prompting(), Runtime("Rocinante-X")
    await prompting.observe(runtime)
    assert prompting.template() == "mistral_v3_tekken"
    assert prompting.replies() == ReplySettings()

    # The choice rewrites the launch file at once; the runtime goes on with its model until it starts again.
    models.launch = {"MODEL_PROFILE": "custom-0123456789ab"}
    await prompting.observe(runtime)
    assert prompting.template() == "mistral_v3_tekken"

    runtime.model = "my-gemma"
    await prompting.observe(runtime)
    replies = prompting.replies()
    assert replies.template == prompting.template() == "gemma4"
    # The stop sequences come with the template; the sampler values stay the base ones.
    assert formatter_for(replies.template).stop_sequences("Marco")[0] == "<turn|>"
    assert replies.temperature == ReplySettings().temperature


@pytest.mark.anyio
async def test_a_runtime_that_cannot_tell_leaves_the_launch_file_to_decide() -> None:
    for model in (None, "fake-model.gguf"):
        models = Models({"MODEL_PROFILE": "custom-0123456789ab"})
        prompting = models.prompting()
        assert prompting.template() == "mistral_v3_tekken", "nothing was read yet"
        await prompting.observe(Runtime(model))
        assert prompting.template() == "gemma4"
        # A profile without a known file is followed through the launch file, read again each time.
        models.launch = {"MODEL_PROFILE": "rocinante-x-12b"}
        await prompting.observe(Runtime(model))
        assert prompting.template() == "mistral_v3_tekken"


@pytest.mark.anyio
async def test_the_loaded_model_keeps_its_format_when_its_registration_is_removed() -> None:
    models = Models({"MODEL_PROFILE": "rocinante-x-12b"})
    prompting, runtime = models.prompting(), Runtime("my-gemma")
    await prompting.observe(runtime)
    del models.templates["my-gemma"]
    await prompting.observe(runtime)
    assert prompting.template() == "gemma4"
    await prompting.observe(Runtime(None))
    assert prompting.template() == "gemma4", "one unanswered question changes nothing"
    # Registered again with another family: the new one counts.
    models.templates["my-gemma"] = "chatml"
    await prompting.observe(runtime)
    assert prompting.template() == "chatml"


@pytest.mark.anyio
async def test_a_missing_launch_file_or_an_unknown_profile_keeps_the_base_template() -> None:
    for launch in (None, {}, {"MODEL_PROFILE": "custom-ffffffffffff"}):
        prompting = Models(launch).prompting()
        await prompting.observe(Runtime(None))
        assert prompting.template() == "mistral_v3_tekken"


def test_services_accept_a_fixed_value_or_a_source() -> None:
    assert current_template("chatml") == "chatml"
    assert current_template(lambda: "gemma4") == "gemma4"
    fixed = ReplySettings(max_length=300)
    assert current_settings(fixed) is fixed
    assert current_settings(lambda: fixed) is fixed
    assert current_settings(None) == ReplySettings()
