"""Lyrveil's content policy, in two mirrored files (ADR 0062): `forbidden` holds every limit for text and images,
`allowed` what is let through or always added.

Both files hold data only. They read no setting, no environment variable and no file, so only a code change can change
a rule (ADR 0018; tests/unit/test_content_guard.py checks it). The code that applies the rules reads them from there:
the content guard, the chat and structured-task prompts, the card and persona models and the image prompt builder.
"""


def word_list(text: str) -> tuple[str, ...]:
    """Returns the comma-separated entries of `text`, in order, with their spaces collapsed and without blanks."""
    return tuple(" ".join(entry.split()) for entry in text.split(",") if entry.strip())
