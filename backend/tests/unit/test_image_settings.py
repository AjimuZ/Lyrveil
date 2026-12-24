"""The image settings of each style (ADR 0104): a source that follows the user's choice is asked for the profile and the
style of the picture, and a fixed value never draws the other style."""

from lyrveil.domain.card import RenderStyle
from lyrveil.images.settings import DEFAULT_SETTINGS, ImageSettings, current_image_settings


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
