"""ActivePrompting: the prompt format of the text model that the runtime has loaded (ADR 0055).

The launch file names the profile of the next load: a profile change rewrites it at once, while the runtime goes on with
the model it has until **Applica ora** or its next start. So the runtime itself is asked for its model before each text
stage, under the lease of that stage, which no reload can interrupt. The launch file is read only when the runtime does
not answer or its model has no profile. A profile whose template cannot be found keeps the base template, so a damaged
or missing launch file never stops a reply.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from anyio import to_thread

from lyrveil.catalog import TextTemplate
from lyrveil.ports.text_runtime import TextRuntime, TextRuntimeError
from lyrveil.services.chat_inference import ReplySettings

LaunchReader = Callable[[], dict[str, str] | None]
TemplateLookup = Callable[[str], TextTemplate | None]
LoadedLookup = Callable[[str], TextTemplate | None]


@dataclass(frozen=True)
class _Loaded:
    """The template of the prompts, and the model it was found for, None when it comes from the launch file."""

    template: TextTemplate
    model: str | None = None


class ActivePrompting:
    """The template and reply settings of the loaded text model.

    `loaded_template` maps the model name that the runtime reports to its template family, or None when no profile has
    that file. `launch_settings` returns the KEY=VALUE values of the launch file (None when it is missing), and
    `template_of` maps a profile id to its template family, or None for an unknown id. `base` gives every other reply
    setting. The sampler values do not change with the profile, because the `nemo` and `generic` presets hold the same
    values (docs/prompting.md, Sampler presets), and the stop sequences follow the template.

    `observe` reads the model; `template` and `replies` answer from what it found last, the base before the first call.
    """

    def __init__(
        self,
        base: ReplySettings,
        launch_settings: LaunchReader,
        template_of: TemplateLookup,
        loaded_template: LoadedLookup,
    ) -> None:
        self._base = base
        self._launch_settings = launch_settings
        self._template_of = template_of
        self._loaded_template = loaded_template
        self._loaded = _Loaded(base.template)

    async def observe(self, runtime: TextRuntime) -> None:
        """Finds the template of the model `runtime` has loaded. JobScheduler calls it before each text stage, under
        the stage's lease. A runtime that does not answer raises nothing here: the stage meets the same failure."""
        try:
            model = (await runtime.info()).model
        except TextRuntimeError:
            model = None
        self._loaded = await to_thread.run_sync(self._find, model)

    def _find(self, model: str | None) -> _Loaded:
        template = None if model is None else self._loaded_template(model)
        if template is not None:
            return _Loaded(template, model)
        if self._loaded.model is not None and model in (None, self._loaded.model):
            # The same model as before: it did not answer now, or its registration was removed while it runs.
            return self._loaded
        profile_id = (self._launch_settings() or {}).get("MODEL_PROFILE")
        launched = None if profile_id is None else self._template_of(profile_id)
        return _Loaded(launched or self._base.template)

    def template(self) -> TextTemplate:
        """Returns the template family of the loaded model, as `observe` last found it."""
        return self._loaded.template

    def replies(self) -> ReplySettings:
        """Returns the base reply settings with the template of the loaded model."""
        template = self.template()
        return self._base if template == self._base.template else replace(self._base, template=template)
