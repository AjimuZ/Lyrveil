"""T-VOC-13: a voice message asked for in words, in Italian and in English (ADR 0114)."""

import pytest

from lyrveil.images.request_detector import detect_image_request_any
from lyrveil.voice.request_detector import detect_voice_request, detect_voice_request_any

ITALIAN = [
    "Mandami un vocale",
    "mi mandi un vocale?",
    "Dai, mandami un bel messaggio vocale lungo",
    "puoi mandarmi un audio?",
    "Mi puoi mandare un vocale?",
    "Fammi sentire la tua voce",
    "Non ho voglia di leggere, mandami un vocale",
    "Ti va di mandarmi un vocale?",
    "Rispondimi con un vocale",
    "rispondimi a voce",
    "Dimmelo con un audio",
    "Raccontami tutto in un vocale",
    "Vorrei sentire la tua voce",
    "Che ne dici di un vocale?",
    "Mandami dei vocali",
    "MANDAMI UN VOCALE!!!",
    "Ciao! Come stai? Mi fai un vocale?",
    "Invece di scrivere mandami un vocale",
    "Vorrei che mi mandassi una nota vocale",
    "Mandami per favore un bel vocale",
    "Mi registri un messaggio vocale?",
    "Perché non mi mandi un vocale?",
    "Mi manca la tua voce, mandami un vocale",
    "Mandatemi un vocale",
    "Ragazzi, mi mandate dei vocali?",
    "Perché non mi mandate un vocale?",
    "Potete mandarmi un audio?",
    "Rispondetemi a voce",
    "Mi rispondete con un messaggio vocale?",
    "Vorrei sentire le vostre voci",
]
ENGLISH = [
    "send me a voice message",
    "Can you send me a voice note?",
    "I want to hear your voice",
    "could you please send a voice note",
    "reply with a voice message",
    "I'd love a voice note from you",
    "Let me hear your voice",
    "Don't text, send me an audio",
    "Send voice note",
]
ORDINARY = [
    "Non mandarmi vocali",
    "Non mandatemi vocali",
    "Mandatemi un messaggio, non un vocale",
    "Avete sentito il mio vocale?",
    "Rispondete al vocale di prima",
    "Hai sentito il mio vocale?",
    "Ti mando un vocale dopo",
    "Smettila di mandarmi vocali",
    "Scrivimi invece di mandarmi un vocale",
    "Mandami un messaggio, non un vocale",
    "Mandami un messaggio dopo il vocale",
    "Mi è piaciuto il tuo vocale",
    "Vuoi che ti mandi un vocale?",
    "Luca mi manda sempre vocali",
    "Lei mi manda un vocale al giorno",
    "Odio i vocali",
    "Che bella voce che hai",
    "Mandami una foto",
    "Fammi sapere quando hai ascoltato l'audio",
    "Rispondi al vocale di prima",
    "Non voglio un vocale",
    "Posso mandarti un vocale?",
    "Don't send me voice notes",
    "Did you hear my voice note?",
    "I'll send you a voice note",
    "Send me a text after the voice note",
    "They send me voice messages all day",
    "I love your voice",
    "She wants to send a voice note",
    "Stop sending me voice notes",
    "Can I send you a voice note?",
    "Send me a text, not a voice message",
]


@pytest.mark.parametrize("message", ITALIAN + ENGLISH)
@pytest.mark.parametrize("language", ["it", "en", "fr", None])
def test_a_voice_message_is_asked_for_in_either_language_whatever_the_chat_speaks(
    message: str, language: str | None
) -> None:
    assert detect_voice_request_any(message, language) is True
    # The photo has its own detector, which comes first (ADR 0054).
    assert detect_image_request_any(message, language) is False


@pytest.mark.parametrize("message", ORDINARY)
def test_speaking_of_voice_messages_asks_for_none(message: str) -> None:
    assert detect_voice_request_any(message, "it") is False


def test_a_language_without_lists_never_matches() -> None:
    assert detect_voice_request("Mandami un vocale", "fr") is False
    assert detect_voice_request("Mandami un vocale", "it") is True
