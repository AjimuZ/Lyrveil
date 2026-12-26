"""Values of contextual image proposals that hold without a database (docs/image-generation.md, Contextual mode)."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

# docs/image-generation.md (Contextual mode): a proposal nobody answered expires after this many hours.
PROPOSAL_TTL_HOURS = 24
# The model is asked at most once per conversation in this many minutes, whatever came of the last question.
PROPOSAL_COOLDOWN_MINUTES = 60
# docs/configuration.md (`images.proposal_min_messages`): the messages between a question, or a photo, and the next
# question.
DEFAULT_MIN_MESSAGES = 20
# Words that do not name the photo, such as "mandamela", mean the one that is offered while at most this many messages
# of the character came after the message that the proposal followed. Later they speak of something newer.
PROPOSAL_NEAR_REPLIES = 2
# `offer` in the payload of the image job of an accepted proposal: how the user said yes. A button leaves no message for
# the photo to answer, words do.
OFFER_BY_BUTTON = "button"
OFFER_BY_WORDS = "words"


class ImageProposalResult(BaseModel):
    """The structured decision of the `image_proposal` step. `propose` false means the character has nothing to show;
    `scene` is what the picture would show and `reason` why now. The model's output is untrusted until validated."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    propose: bool
    scene: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
