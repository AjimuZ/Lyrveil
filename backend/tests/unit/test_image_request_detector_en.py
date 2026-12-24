"""T-IMG-03, the English lists (ADR 0099): the photo requests one writes in a chat are found, ordinary English sentences
are not, and neither language's lists match the other's everyday sentences."""

import pytest

from lyrveil.images.request_detector import detect_image_request, detect_image_request_any
from unit.test_image_request_detector import NEGATIVE as ITALIAN_NEGATIVE
from unit.test_image_request_detector import VIEW_NEGATIVE as ITALIAN_VIEW_NEGATIVE

POSITIVE = [
    "Send me a photo",
    "send me a pic",
    "Send me a picture of you at the harbour",
    "Please send me a selfie",
    "Can you send me a photo?",
    "Can you please send me a pic?",
    "Could you send me a picture of your room?",
    "Would you send me a selfie before bed?",
    "Will you send me a photo?",
    "can u send me a pic",
    "Would you mind sending me a photo?",
    "Do you want to send me a selfie?",
    "Why don't you send me a photo?",
    "Why don\N{RIGHT SINGLE QUOTATION MARK}t you send me a photo?",
    "Why not send me a picture?",
    "You should send me a selfie",
    "I want you to send me a photo",
    "I'd like you to send me a picture of the garden",
    "I'm bored, send me a photo",
    "I'm at work. Send me a selfie!",
    "Send another pic",
    "Send me two more photos",
    "Send me the picture you took this morning",
    "Now send me a photo of the cat",
    "Show me a photo",
    "Show me your latest drawing",
    "Show me the picture",
    "Can you show me a photo of your room?",
    "Could you show me your drawings?",
    "Let me see a picture of you",
    "Let me see the photo",
    "Let me see your selfie, come on",
    "Take a photo of yourself",
    "Take a selfie and send it to me",
    "Take a selfie",
    "Take a mirror selfie for me",
    "Take another picture",
    "Go take a selfie",
    "Can you take a picture of the view?",
    "Could you take a selfie right now?",
    "I want you to take a selfie",
    "Snap a pic",
    "Draw me a portrait",
    "Draw me something, a quick sketch",
    "Draw a picture of us",
    "Can you draw me a sketch?",
    "Make me a drawing",
    "Create an image of the two of us",
    "Generate a portrait of yourself",
    "Share a selfie",
    "Text me a pic when you get home",
    "Give me a selfie",
    "gimme a pic",
    "I want a photo of you",
    "I want another selfie",
    "I'd like a picture of you in that dress",
    "I'd love a selfie",
    "I would love a photo of you",
    "I want to see a picture of you",
    "I want to see your photos",
    "I'd love to see your drawings",
    "Can I have a photo?",
    "Can I see a picture of you?",
    "Could I get a selfie?",
    "May I see a photo of you?",
    "How about a selfie?",
    "What about a photo?",
    "SEND ME A PHOTO",
    # Seen missed in a second set of phrases, written after the lists.
    "Wanna send me a pic?",
    "One more selfie please",
    "I need a photo of you for my wallpaper",
    "Send pics",
]

# Sentences of an ordinary chat that hold an image noun, a request verb or both.
NEGATIVE = [
    "Don't send me photos",
    "Please don't send me a picture",
    "Never send me a selfie",
    "No more pictures please",
    "I can't send you a photo now",
    "I'll send you a photo later",
    "I will take a photo of the sunset",
    "I take a photo of my lunch every day",
    "I took a photo",
    "I already sent you a picture",
    "Did you take a picture?",
    "Did you send me a photo?",
    "Why didn't you send me a photo?",
    "Why would you send me that picture?",
    "How can you send a photo from here?",
    "She wants to send a picture to her mum",
    "They send me photos all the time",
    "My friends send me pictures of their food",
    "My parents always send me photos",
    "He asked me to take a photo of them",
    "Let's take a selfie",
    "Let me take a photo of you",
    "We should take a picture together",
    "Take a look at the photo",
    "Take a look at this picture",
    "Take a seat, the photo can wait",
    "What a nice photo!",
    "Nice pic",
    "That picture made me laugh",
    "I love your photo",
    "I love the picture you sent",
    "The photo you sent me is beautiful",
    "The picture is on the wall",
    "I have a photo of the harbour",
    "I get the picture",
    "You get the picture",
    "Picture this: a beach and nobody around",
    "I look awful in photos",
    "My photographer is late",
    "I was drawing a portrait",
    "She draws portraits for a living",
    "I can draw a picture in five minutes",
    "I bought a new picture frame",
    "Send me a message when you get home and then we will talk about the photo",
    "Send me a message",
    "Send me the address",
    "Send a hug to your sister",
    "Show me how to edit a photo",
    "Show me how you take a photo",
    "Show me the money",
    "Give me a minute",
    "Give me a call when you see the picture",
    "Can I have a look at the photo?",
    "Can I get a copy of that picture?",
    "Can I have a coffee?",
    "Create a folder for the pictures",
    "Make me a sandwich",
    "Draw a line under it",
    "Do you like the picture?",
    "Do you have any photos?",
    "It was a picture perfect day",
    "The film has great images",
    "I have to take some pictures at work tomorrow",
    "Is that you in the photo?",
    "When you send me a selfie I smile",
    "Whenever I want a photo I ask",
    "I'll go to the beach and take some photos",
    "Tomorrow I'll wake up early and take some pictures of the sunrise",
    "I need to renew my passport and take a new photo",
    "We could go to the mountains and take a picture together",
    "They stop in front of the church and take a photo",
    "I have lunch with my sister and then take a photo of the harbour",
    "How are you?",
    "Good morning",
    "",
]

VIEW_POSITIVE = [
    "Show me!",
    "Show me please",
    "Come on, show me",
    "Show me now",
    "Show me what you're wearing",
    "Show me what you are wearing today",
    "Show me how you look",
    "Show me where you are",
    "Show me what you made",
    "Show me what you're doing",
    "Show me how it turned out",
    "Show me your hands",
    "Show me your new haircut",
    "Show me your room",
    "Show me your outfit",
    "Show me the dress",
    "Show me the cat!",
    "Show me the view",
    "Show me your smile",
    "Can you show me?",
    "Can you show me what you're wearing?",
    "Could you show me your room?",
    "Can I see?",
    "Can I see your face?",
    "Can I see the cake?",
    "Can I see what you're wearing?",
    "May I see your tattoo?",
    "Let me see you",
    "Let me see you in that dress",
    "Let me see your outfit",
    "Let me see the new haircut",
    "Let me see it!",
    "Let me see what you're wearing",
    "Let me have a look",
    "I want to see you",
    "I want to see you right now",
    "I want to see you in your pajamas",
    "I want to see you wearing that dress",
    "I want to see your face",
    "I want to see where you are",
    "I'd love to see you",
    "I'd love to see your new shoes",
    "I wanna see you",
    "Can I see you?",
    "Let me look at you",
    "Can I see them?",
    "Let's see it",
    "Let's see that outfit",
    "Let me see that new dress",
    "I'd like to see how you look in it now",
]

VIEW_NEGATIVE = [
    "Let me see...",
    "Let me see, I think it was Monday",
    "Let me see if I can come",
    "Let me see what I can do",
    "I want to see you tonight",
    "I want to see you again",
    "I want to see you soon",
    "I want to see you in Rome",
    "I want to see you happy",
    "I want to see you smile",
    "I want to see you at the office",
    "I want to see you for dinner",
    "Can I see you tomorrow?",
    "Can I see you on Friday?",
    "Can I see you in person?",
    "When can I see you?",
    "Can't wait to see you",
    "I can't wait to see your face",
    "I don't want to see you sad",
    "It was good to see you",
    "That's the film I want to see",
    "I want to see that film",
    "I'd love to see the sea with you",
    "I'd love to see Japan one day",
    "Do you want to see my room?",
    "I can see your house from here",
    "I can see you",
    "See you later",
    "See you tomorrow",
    "I see",
    "Show me how to bake a cake",
    "Show me how it works",
    "Show me the way to your room",
    "Show me the way",
    "Show me some respect",
    "Show me that you love me",
    "Show me love",
    "Show me your best",
    "Show me your point of view",
    "Show me what you can do",
    "Show me tomorrow",
    "You never show me anything",
    "They will show me the room",
    "He wants to show me his room",
    "My sister is going to show me the dress",
    "Can you show me the way to the station?",
    "Can you show me how to do it?",
    "Can I see a doctor today?",
    "Can I see you as a friend?",
    "Did you see the cat?",
    "I saw your sister yesterday",
    "What can I see there?",
    "Let me know",
    "Let me see the menu",
    "Look at you!",
    "The show starts at nine",
]


def test_the_lists_are_large_enough() -> None:
    assert len(POSITIVE) >= 50
    assert len([phrase for phrase in NEGATIVE if phrase.strip()]) >= 50


@pytest.mark.parametrize("message", POSITIVE)
def test_a_request_phrase_and_an_image_noun_make_a_request(message: str) -> None:
    assert detect_image_request(message, "en") is True


@pytest.mark.parametrize("message", NEGATIVE)
def test_ordinary_english_with_an_image_noun_or_a_request_verb_is_not_a_request(message: str) -> None:
    assert detect_image_request_any(message, "en") is False


@pytest.mark.parametrize("message", VIEW_POSITIVE)
def test_asking_to_see_the_character_or_what_it_can_show_is_a_request(message: str) -> None:
    assert detect_image_request(message, "en") is True


@pytest.mark.parametrize("message", VIEW_NEGATIVE)
def test_a_wish_to_meet_or_to_see_something_else_is_not_a_request(message: str) -> None:
    assert detect_image_request_any(message, "en") is False


@pytest.mark.parametrize("message", ITALIAN_NEGATIVE + ITALIAN_VIEW_NEGATIVE)
def test_the_english_lists_do_not_match_ordinary_italian(message: str) -> None:
    # Every message is read with the lists of both languages (ADR 0065).
    assert detect_image_request(message, "en") is False


@pytest.mark.parametrize(
    "message",
    [
        "Go to the window and take a photo",
        "Be good and send me a selfie",
        "I want you to go to the mirror and take a selfie",
        "Could you go outside and take a picture?",
        "I'm in bed and I want a photo of you",
        "I'm home so be nice and send me a pic",
        "I miss you, go to the mirror and then take a selfie",
    ],
)
def test_a_request_joined_to_what_comes_before_it_is_still_one(message: str) -> None:
    assert detect_image_request(message, "en") is True


def test_a_phrase_that_holds_the_noun_needs_no_other_one() -> None:
    assert detect_image_request("take a photo", "en") is True
    assert detect_image_request("take a break from the photo", "en") is False
