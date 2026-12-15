"""ActivePrompting: the prompt format of the text profile that the runtime loads (ADR 0055).

The text runtime loads the profile its launch file names (`MODEL_PROFILE`), so that file is what decides the format of
every prompt. Each job reads it again: a profile applied with **Applica ora**, or a backend restart, changes the
format of the next prompt without rebuilding a service. A profile whose template cannot be found keeps the base
template, so a damaged or missing launch file never stops a reply.
"""

from collections.abc import Callable
from dataclasses import replace
from threading import Lock

from lyrveil.catalog import TextTemplate
from lyrveil.services.chat_inference import ReplySettings

LaunchReader = Callable[[], dict[str, str] | None]
TemplateLookup = Callable[[str], TextTemplate | None]


class ActivePrompting:
    """The template and reply settings of the loaded text profile.

    `launch_settings` returns the KEY=VALUE values of the launch file (None when it is missing); `template_of` maps a
    profile id to its template family, or None for an unknown id. `base` gives every other reply setting. The sampler
    values do not change with the profile, because the `nemo` and `generic` presets hold the same values
    (docs/prompting.md, Sampler presets).
    """

    def __init__(self, base: ReplySettings, launch_settings: LaunchReader, template_of: TemplateLookup) -> None:
        self._base = base
        self._launch_settings = launch_settings
        self._template_of = template_of
        self._lock = Lock()
        self._cached: tuple[str, TextTemplate] | None = None

    def template(self) -> TextTemplate:
        """Returns the template family of the profile the launch file names, or the base template."""
        profile_id = (self._launch_settings() or {}).get("MODEL_PROFILE")
        if profile_id is None:
            return self._base.template
        with self._lock:
            if self._cached is not None and self._cached[0] == profile_id:
                return self._cached[1]
        found = self._template_of(profile_id) or self._base.template
        with self._lock:
            self._cached = (profile_id, found)
        return found

    def replies(self) -> ReplySettings:
        """Returns the base reply settings with the template of the loaded profile."""
        template = self.template()
        return self._base if template == self._base.template else replace(self._base, template=template)
