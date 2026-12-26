"""T-IMG-29: a message that asks to send the photo that the character offers, in Italian and in English (ADR 0117)."""

import pytest

from lyrveil.images.offer_answer import AROUND_FILE, PHOTO_FILE, SEND_FILE, takes_offer
from lyrveil.images.request_detector import NEGATIONS_FILE
from lyrveil.memory.request_words import phrases, words_of

NAME = "Luna"
SCENE = "un selfie di Luna sul divano"
# Messages that name the photo: whatever came after the offer, they mean that one.
NAMING = [
    "Mandami la foto",
    "Sì dai, mandami la foto",
    "Grazie, mandami la foto",
    "Sì grazie, mandami questa foto",
    "Mandami quella foto!",
    "mi mandi la foto per favore?",
    "Perfetto, invia la foto",
    "Mostrami la foto",
    "Fammi vedere la foto",
    "Fammi vedere, dai, mandami la foto",
    "Sì, manda la foto, sono curioso",
    "Voglio la foto",
    "Posso vedere quella foto?",
    "Perché no, mandami la foto",
    "Sì Luna, mandami la foto",
    "Sì, mandami pure la foto",
    "Mandami subito la foto!",
    "Dai, mandami adesso quella foto",
    "Fammi vedere un po' la foto",
    "Vorrei tanto vedere la foto",
    "Mandami, Luna, la foto",
    "Mandami la fotografia",
    "Dai, mandami 'sta foto",
    "Mi puoi mandare la foto?",
    "Sì, mandami il selfie",
    "Fammi vedere quel selfie!",
    "Me la fai vedere la foto?",
    "La foto, mandamela!",
    "Sure, send me the photo",
    "yeah send the pic",
    "Send me that picture",
    "Could you send me the picture, please?",
    "Of course, show me the photo",
    "Can I see that photo?",
    "I can't wait, send me the photo!",
    "Luna, let me see the pic",
    "Could you please send me the photo?",
    "can you please just send me the photo",
    "I'd really like to see that picture",
    "Send the photo over",
    "Send me the photograph",
    "I would like to see the photo",
    "Yes, send me the selfie",
]
# Messages that ask to send or to show something: they mean the offer only while it is the last thing the two spoke of.
ITALIAN = [
    "Mandamela",
    "mandala",
    "Manda!",
    "Ok, manda",
    "Mandamelo!",
    "Sì, mandamela",
    "Sì! Mandala, per favore.",
    "Certo, mandala pure",
    "Volentieri, mandamela subito",
    "Ok va bene, inviamela",
    "mostramela",
    "Fammela vedere",
    "Fammi vedere!",
    "fammi vedere dai",
    "Voglio vedere!",
    "Voglio vederla!",
    "Sì, voglio vederla adesso",
    "Me la mandi?",
    "Sì grazie, me la mandi?",
    "Posso vedere?",
    "Posso vederla?",
    "Puoi mandarmela",
    "Vorrei tanto vederla",
    "Certo che sì, mandamela",
    "Ma certo che la voglio vedere, mandamela",
    "SÌ SÌ MANDALA",
    "Si, mandala 😍",
    "Sì 😊📸 mandamela ❤️",
    "sì... mandala",
    "Va bene.\nMandala",
    "Dai su, mostramela",
    "Amore, mandamela",
    "Ma certo, fammela vedere",
    "Yes, mandala",
    "Perché no, manda!",
    "Magari! Mandamela",
    "Eccome, mandamela",
    "Non vedo l'ora, mandamela",
    "Mandamela così la vedo",
    "Mandamela, che sono curiosa",
    "Mandamela, se ti va",
    "Mandami una foto",
    "Sì, mandami una foto",
    "Sì dai, inviami una foto!",
    "Mi mandi una foto?",
    "Vorrei una foto",
    "Luna, mandamela!",
    "Mandamela Luna",
    "Luna! Fammi vedere",
    "Mandami pure una foto",
    "Sì, me la puoi mandare",
    "Mandami un selfie",
    "Fammi un po' vedere",
    "Voglio davvero vederla",
]
ENGLISH = [
    "Send it",
    "yes, send it",
    "Yes please, send it!",
    "show me",
    "Show me!",
    "Yes, let me see!",
    "Let me see please",
    "Let me see it please",
    "Ok send it to me now",
    "Can you send it?",
    "I want to see it",
    "I'd love to see it",
    "Can I see it?",
    "YES SEND IT 🔥",
    "oh yes, show it to me",
    "send it over",
    "Thanks, send it",
    "Why not, send it",
    "I can't wait, show me!",
    "Send it, if you want",
    "Send me a photo",
    "Yes, send me a pic",
    "Can you send me a photo?",
    "Send it, Luna",
    "Luna, show me",
    "Can you please send it?",
    "I'd really like to see it",
    "Just let me see it",
    "Yes, you can send it",
    "Send me a selfie",
    "Send it right now to me",
]
# A yes to nothing in particular, another photo, somebody else, another time, a no, and what only speaks of a photo.
OTHER = [
    "",
    "😍",
    "Luna",
    "Sì",
    "Sì, dai",
    "Sì Luna",
    "Certo",
    "Perché no?",
    "Magari!",
    "Non vedo l'ora!",
    "Non vedo l'ora di vederla",
    "La voglio!",
    "Va bene, grazie",
    "La foto",
    "Sii mandaaaa",
    "Mandami una foto del gatto",
    "Mandami una tua foto",
    "Mandami un'altra foto",
    "Sì, mandami una foto di te",
    "Mandami la foto del gatto",
    "Mandami la foto del quadro",
    "Mandami la tua foto",
    "Mandami la foto di Luna",
    "Mandami pure la foto del gatto",
    "Mandami subito un'altra foto",
    "Mandami domani la foto",
    "Mandami prima la foto",
    "Mandami, no, la foto",
    "La foto, sì, dai",
    "Tanto la foto",
    "Mandala a Marta",
    "Mandala a tua sorella",
    "Mandala domani",
    "Sì, ma mandala più tardi",
    "Mandala via",
    "Marta, mandala",
    "Fammi vedere come sei vestita",
    "Fammi vedere il gatto",
    "Voglio vederti",
    "Voglio vederla di persona",
    "Mandami un vocale",
    "No grazie",
    "No, mandala dopo",
    "Luna, no",
    "Non mandarla",
    "Non mandarmela",
    "Non mandare la foto",
    "Non mandarmi una foto",
    "Non voglio vederla",
    "Perché non mandarla?",
    "Non vedo la foto",
    "Sì. No, non mandarla",
    "Te la mando io",
    "Chi manda la foto?",
    "Lei manda la foto",
    "Ho mandato la foto",
    "Yes",
    "Sure, ok",
    "Why not?",
    "I can't wait!",
    "The photo",
    "Send me a photo of the cat",
    "Send me a photo of you",
    "Send me another photo",
    "Send me Luna's photo",
    "Could you please send me your photo?",
    "Can you please not send it",
    "It's over",
    "Really?",
    "Send it to Marta",
    "Send it tomorrow",
    "Send it back",
    "Show me how to cook it",
    "Show me your room",
    "Let me see, it was Monday",
    "Let me see",
    "Let me see... yes!",
    "Let me see, yes ok",
    "Let me see if you can",
    "Send me a voice message",
    "Don't send it",
    "Do not send it",
    "Don't send me the photo",
    "Please don't show me",
    "Not now, send it later",
    "I can't see it",
    "I can't see the photo",
    "I never want to see it",
    "I'll send it",
    "They send it",
    "Why didn't you send it",
]
# The phrases of the lists that say yes with a negation, normalized.
YES_WITH_A_NO = {
    "it": {"perche no", "non vedo l ora", "non vedo l ora di vederla"},
    "en": {"why not", "i can t wait", "i can t wait to see it", "can t wait", "i cant wait", "cant wait"},
}
LANGUAGES = ["it", "en", "fr", None]


@pytest.mark.parametrize("message", NAMING)
@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("near", [True, False])
def test_a_message_that_names_the_photo_takes_the_offer_as_long_as_it_waits(
    message: str, language: str | None, near: bool
) -> None:
    """In either language, whatever the chat speaks."""
    assert takes_offer(message, language, scene=SCENE, name=NAME, near=near) is True


@pytest.mark.parametrize("message", ITALIAN + ENGLISH)
@pytest.mark.parametrize("language", LANGUAGES)
def test_any_other_request_to_send_or_show_takes_the_offer_only_while_it_is_near(
    message: str, language: str | None
) -> None:
    """Later it speaks of something newer: "Ho finito il quadro!", "Fammi vedere!"."""
    assert takes_offer(message, language, scene=SCENE, name=NAME, near=True) is True
    assert takes_offer(message, language, scene=SCENE, name=NAME, near=False) is False


@pytest.mark.parametrize("message", OTHER)
@pytest.mark.parametrize("language", ["it", "en"])
@pytest.mark.parametrize("near", [True, False])
def test_a_message_that_says_anything_else_does_not_take_the_offer(message: str, language: str, near: bool) -> None:
    assert takes_offer(message, language, scene=SCENE, name=NAME, near=near) is False


@pytest.mark.parametrize(
    ("scene", "takes"),
    [("un selfie di Luna sul divano", True), ("Un Selfie!", True), ("il sole che cala dietro le barche", False)],
)
@pytest.mark.parametrize("message", ["Mandami il selfie", "Mandami un selfie", "Send me that selfie"])
def test_a_selfie_is_what_was_offered_only_when_the_offer_is_one(scene: str, takes: bool, message: str) -> None:
    """With the sunset on the card, the selfie is another photo."""
    assert takes_offer(message, "it", scene=scene, name=NAME, near=True) is takes
    assert takes_offer("Mandamela", "it", scene=scene, name=NAME, near=True) is True


@pytest.mark.parametrize(
    ("name", "message", "takes"),
    [
        ("Anna Maria", "Anna Maria, mandamela", True),
        ("Anna Maria", "Mandamela Anna", True),
        ("Zoë", "zoe mandala", True),
        ("Jean-Luc", "Jean Luc, send it", True),
        ("Nerea", "Luna, mandamela", False),
        ("Marta", "Mandala a Marta", False),
        ("Nerea", "Fammi vedere Marta", False),
    ],
)
def test_only_the_first_name_of_the_character_changes_nothing(name: str, message: str, takes: bool) -> None:
    """With each of its words alone, in any letters. The name of somebody else says to whom, or whose photo."""
    assert takes_offer(message, "it", scene=SCENE, name=name, near=True) is takes


@pytest.mark.parametrize("code", ["it", "en"])
def test_each_phrase_of_the_lists_does_what_its_list_says(code: str) -> None:
    photo, send, around = (phrases(code, file) for file in (PHOTO_FILE, SEND_FILE, AROUND_FILE))
    assert photo
    assert send
    assert not photo & send

    def takers(listed: frozenset[tuple[str, ...]], near: bool) -> set[tuple[str, ...]]:
        return {phrase for phrase in listed if takes_offer(" ".join(phrase), code, scene=SCENE, name=NAME, near=near)}

    assert takers(photo, near=False) == takers(photo, near=True) == photo
    assert takers(send, near=True) == send
    assert takers(send, near=False) == set()
    assert takers(around, near=True) == set()
    negations = words_of(code, NEGATIONS_FILE)
    denying = {" ".join(phrase) for phrase in photo | send | around if negations.intersection(phrase)}
    assert denying == YES_WITH_A_NO[code]
