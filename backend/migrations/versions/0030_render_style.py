"""The style of a character's pictures, and of each picture (ADR 0104, P26.3).

Revision ID: 0030
Revises: 0025

`character_visual_profiles.render_style` is `anime` or `realistic` and says how the pictures of the character are drawn.
`generated_images.render_style` is the style a picture was drawn in, so it is known also when its image model has left
the catalog or was removed, and a picture is never drawn again in the other style. Every character and every picture
from before this revision is anime. The snapshots in `character_versions` are not touched: a card without the field
reads as anime.

The downgrade drops both columns, and with them the choice of the style.
"""

from alembic import op

revision = "0030"
down_revision = "0025"

_COLUMNS = (
    ("character_visual_profiles", "ck_character_visual_render_style"),
    ("generated_images", "ck_generated_images_render_style"),
)


def upgrade() -> None:
    for table, check in _COLUMNS:
        op.execute(
            f"ALTER TABLE {table} ADD COLUMN render_style TEXT NOT NULL DEFAULT 'anime' "
            f"CONSTRAINT {check} CHECK (render_style IN ('anime', 'realistic'))"
        )


def downgrade() -> None:
    for table, _ in _COLUMNS:
        op.execute(f"ALTER TABLE {table} DROP COLUMN render_style")
