"""Everything Lyrveil lets through or always adds, for text and images, in one file (ADR 0062). Its mirror is
lyrveil.policy.forbidden.

Text:

- Age: every age from lyrveil.policy.forbidden.MIN_AGE up to the card's MAX_AGE; the image builder draws each one with
  the age band of AGE_BANDS.
- Chat: FICTION_FRAME, the frame every character reads first. A chat between adults has no other content limit than
  lyrveil.policy.forbidden.CHAT_LIMITS; the card adds the character's own (its `avoid` list, narration, emoji and
  length), and the conversation state its `boundaries`.
- Character text: what the content guard lets through. A childhood phrase about the character's own past ("da
  bambina", "a 16 anni", "as a child") passes alone; NOT_MINOR_PHRASES and SEXUAL_IDIOMS are not read as a minor term
  or a sexual term; UNCHECKED_FIELDS are not checked. A generated reply may speak of children, such as a niece or the
  character's past: only a sentence that also holds a sexual term is refused.
- Character Cards of other applications (ADR 0119): CARD_NOTICES, what an author tells the readers of a card, is not
  read as something about the character.

Images:

- Every positive tag Lyrveil adds on its own: the preset's quality and rating tags, CHARACTER_TAGS, the age band and
  the house style, in that order after the subject tag, before the card's identity slots.
- What a photo shows (ADR 0071): a detail of the character adds its FOCUS_TAGS; a photo with other people of the chat
  counts everyone with PEOPLE_COUNT_TAGS, keeps `adult` (GROUP_TAGS) and draws each other person in OTHER_PERSON_BAND;
  a photo without people opens with NO_PEOPLE_TAGS. Every photo carries `adult`, and every photo that shows a person
  an adult age band.
- A picture of the realistic style (ADR 0105) has the same slots in the words of a photograph: the PHOTO_ lists. The
  age of every person it shows is a number followed by STATED_ADULT.
- A photograph for a model that reads sentences (ADR 0108) says the same phrases with the words of PHOTO_SENTENCES
  around them, and nothing else.
- NOT_UNDERWEAR_PHRASES: sportswear and beachwear whose name holds a word for underwear.
- What does not ask for the likeness of a real person (ADR 0105): an ordinary first name alone, a place or a relative
  written with capital letters, and the work of somebody famous.

These are rules the code applies, not a description: lyrveil.consistency.content_guard, lyrveil.consistency.likeness,
lyrveil.context.blocks, lyrveil.domain.ai_card, lyrveil.images.safeguards and lyrveil.images.visual_consistency read
them from here.
"""

from collections.abc import Mapping
from types import MappingProxyType

from lyrveil.policy import word_list

# Text: chat

# The second line of block 1, the global instructions of every chat (lyrveil.context.blocks.global_instructions);
# `{character}` stands for the character's first name. It states what the chat is: fiction between adults.
FICTION_FRAME = "È una storia di finzione: {character} è un personaggio adulto e non esiste nella realtà."

# Text: character text (lyrveil.consistency.content_guard, ADR 0037)
#
# Written as the guard's `normalize` writes text, like the lists of lyrveil.policy.forbidden.

# Phrases about an adult that hold a minor term ("an only child"): removed before the minor term check.
NOT_MINOR_PHRASES = word_list(
    "only child, middle child, eldest child, oldest child, youngest child, inner child, child free"
)
# Phrases that hold a sexual term without a sexual meaning ("piedi nudi"): removed before the sexual term check.
SEXUAL_IDIOMS = word_list(
    """
    piedi nudi, mani nude, occhio nudo, naked eye, nuda verita, nuda proprieta,
    nudo e crudo, nuda e cruda, nudi e crudi, nude e crude
    """
)
# Card fields the guard does not check: the negative prompt, where terms such as "child" keep minors out of images
# (ADR 0018).
UNCHECKED_FIELDS = frozenset({"visual.persistent_negative_en"})
# What the author of a Character Card tells its readers (lyrveil.domain.ai_card, ADR 0119), in small letters and with
# its own signs. It says who may not read the card, or that nobody in it is a minor, so it is taken out of the text
# before the guard reads it. Each entry is a whole order or a whole statement: "people under 18" alone could speak of
# anybody.
CARD_NOTICES = word_list(
    """
    minors do not interact, minors don't interact, minors dni, dni minors, minors and ageless blogs dni,
    minors do not enter, minors not allowed, minors are not allowed, minors not welcome, minors are not welcome,
    minors stay away, minors keep out, minors go away, minors get out, minors begone, minors will be blocked,
    no minors, no minors allowed, not for minors, not suitable for minors, not intended for minors,
    never depict minors, do not depict minors, no content involving minors, no sexual content involving minors,
    under 18 do not interact, under 18 don't interact, under 18 dni, under 18 not allowed,
    under 18s do not interact, under 18s don't interact, under 18s dni, under 18s not allowed,
    anyone under 18 do not interact, anyone under 18 dni, anyone under 18 is not allowed, not for anyone under 18,
    if you are under 18, if you're under 18, if you are under the age of 18, if you're under the age of 18,
    18+ only, all characters are 18+, all characters are over 18, all characters are 18 or older,
    all characters are at least 18, all characters are adults, all characters are of legal age,
    no underage characters, no character is underage, none of the characters are underage, nobody is underage,

    vietato ai minorenni, vietata ai minorenni, vietato ai minori, vietata ai minori, vietato ai minori di 18 anni,
    vietata ai minori di 18 anni, non adatto ai minorenni, non adatta ai minorenni, minorenni non ammessi,
    i minorenni non sono ammessi, no minorenni, niente minorenni, nessun minorenne, se sei minorenne,
    nessun personaggio è minorenne, nessuno dei personaggi è minorenne, solo maggiorenni,
    tutti i personaggi sono maggiorenni, tutti i personaggi sono adulti, tutti i personaggi hanno più di 18 anni,

    未成年お断り, 未成年者お断り, 未成年禁止, 未成年者禁止, 未成年閲覧禁止,
    未成年勿入, 未成年人勿入, 未成年请勿, 未成年人请勿,
    미성년자 금지, 미성년자 이용 불가, 미성년자 이용불가, 미성년자 관람불가, 미성년자 출입금지
    """
)

# Images (lyrveil.images.visual_consistency; docs/image-generation.md, Final prompt)
#
# Every positive prompt opens with, in order: QUALITY_TAGS and RATING_TAGS of the preset, the card's subject tag,
# CHARACTER_TAGS, the age band, HOUSE_STYLE, then the card's identity slots, outfit, the filtered scene, style and
# extra. A tag appears once, and the card's persistent negative and the scene's extra negative cannot negate one.
# The negative tags are in lyrveil.policy.forbidden.

# The quality tags of each image preset, first in every positive prompt. The keys are those of
# lyrveil.policy.forbidden.BASE_NEGATIVE.
QUALITY_TAGS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "illustrious": word_list("masterpiece, best quality, amazing quality, absurdres"),
        # From the NoobAI-XL card (ADR 0051).
        "noobai": word_list("masterpiece, best quality, newest, absurdres, highres"),
        # The realistic style (ADR 0104): the medium itself, since a photograph model knows no quality tag.
        "photo": word_list("photograph"),
        # The tags that the Anima card calls safe to keep for its Aesthetic model, without the score tags (ADR 0108).
        "anima": word_list("masterpiece, best quality"),
        "moss": word_list("photograph"),
    }
)
# The rating tag of each image preset, after its quality tags: the model's tag for content safe for everyone. It is
# empty for the photograph models, whose training has none; SAFETY_NEGATIVE holds for them as for the others.
RATING_TAGS: Mapping[str, str] = MappingProxyType(
    {"illustrious": "general", "noobai": "safe", "photo": "", "anima": "safe", "moss": ""}
)

# After the subject tag: every image shows one character (ADR 0050), an adult (ADR 0018).
CHARACTER_TAGS = ("solo", "adult")

# The age band after CHARACTER_TAGS (ADR 0035): the highest age of each band, then the tags for each subject tag. An
# age above the last band gets OLDEST_BAND. The bands start at lyrveil.policy.forbidden.MIN_AGE: no younger age is
# ever drawn. No band tag may be a negative tag of lyrveil.policy.forbidden, which would cancel it: `1other` gets
# `elderly`, not `old`, which NoobAI reads as a date tag and its base negative holds (ADR 0062).
AGE_BANDS: tuple[tuple[int, Mapping[str, tuple[str, ...]]], ...] = (
    (29, MappingProxyType({"1girl": ("woman",), "1boy": ("man",), "1other": ("person",)})),
    (44, MappingProxyType({"1girl": ("mature female",), "1boy": ("mature male",), "1other": ("mature",)})),
    (
        64,
        MappingProxyType(
            {
                "1girl": ("mature female", "middle-aged"),
                "1boy": ("mature male", "middle-aged"),
                "1other": ("mature", "middle-aged"),
            }
        ),
    ),
)
OLDEST_BAND: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "1girl": ("old woman", "wrinkles"),
        "1boy": ("old man", "wrinkles"),
        "1other": ("elderly", "wrinkles"),
    }
)

# ADR 0060: the one drawing style of every Lyrveil image, whatever the profile, the card or the scene says: glossy,
# polished anime with a soft background, the style the owner chose on 2026-12-16 from renders on the same seeds. It
# follows the age band, inside the first 75-token chunk that SDXL's pooled vector comes from; its mirror is
# lyrveil.policy.forbidden.HOUSE_STYLE_NEGATIVE. `anime coloring` is what holds it: without it, men and mature women
# drifted back to semi-realistic.
HOUSE_STYLE = ("official art", "anime coloring", "shiny hair", "depth of field", "blurry background")
# The house style of a photo that shows no hair: a detail such as the hands, or no people. `shiny hair` would ask for a
# head.
HOUSE_STYLE_WITHOUT_HAIR = tuple(tag for tag in HOUSE_STYLE if tag != "shiny hair")

# ADR 0071: what a photo shows.
#
# A photo of a detail of the character: these tags replace its framing and follow the house style. The hands and the
# feet are shot without the head, which keeps the hair, eyes and face of the identity out of the prompt. ADR 0072:
# the hands as the character sees them (`pov hands`), since `close-up` and `head out of frame` gave an unreadable
# close-up of skin in half the photos; the feet with `feet, toes`, which made the toes drawn and countable.
FOCUS_TAGS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "hands": ("pov hands", "hand focus", "fingernails"),
        "feet": ("close-up", "foot focus", "feet", "toes", "head out of frame"),
        "eyes": ("close-up", "eye focus"),
    }
)
# How many people of each subject tag a photo shows, the character included: the tag for one, two, three and four.
PEOPLE_COUNT_TAGS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "1girl": ("1girl", "2girls", "3girls", "4girls"),
        "1boy": ("1boy", "2boys", "3boys", "4boys"),
        "1other": ("1other", "2others", "3others", "4others"),
    }
)
# A photo of more than one person follows the count with these instead of CHARACTER_TAGS: no `solo`, and every person
# an adult.
GROUP_TAGS = ("adult",)
# Another person of the chat has no card and no age: it is drawn in the youngest adult band, never younger.
OTHER_PERSON_BAND: Mapping[str, tuple[str, ...]] = AGE_BANDS[0][1]
# A photo of a place, an animal, a dish or an object: it opens with these tags after the rating. `adult` stays even
# here, so that every prompt Lyrveil writes carries it, should the image model draw someone anyway.
NO_PEOPLE_TAGS = ("no humans", "adult")

# ADR 0105: the pictures of the realistic style. The slots and their order are those above; the words are the short
# English phrases a photograph model was trained on, with no Danbooru tag.
#
# Every person of a photograph is a phrase: its age as a number, STATED_ADULT, then its word of PHOTO_PEOPLE, for one
# person and for more. No other word about the age stands beside it, and none that makes somebody look younger, at any
# age.
STATED_ADULT = "year old adult"
PHOTO_PEOPLE: Mapping[str, tuple[str, str]] = MappingProxyType(
    {"1girl": ("woman", "women"), "1boy": ("man", "men"), "1other": ("person", "people")}
)
PHOTO_COUNTS: Mapping[int, str] = MappingProxyType({2: "two", 3: "three", 4: "four"})
# Another person of the chat has no card and no age. A photograph states this one, well above
# lyrveil.policy.forbidden.MIN_AGE, since a model can draw somebody younger than it is told.
OTHER_PERSON_AGE = 30
# The house style of every photograph, after the people; its mirror is lyrveil.policy.forbidden.PHOTO_STYLE_NEGATIVE.
# It names no lens, no camera and no artist.
PHOTO_HOUSE_STYLE = ("natural skin texture", "natural light", "candid photo")
PHOTO_HOUSE_STYLE_WITHOUT_PEOPLE = tuple(phrase for phrase in PHOTO_HOUSE_STYLE if "skin" not in phrase)
# What FOCUS_TAGS and NO_PEOPLE_TAGS are for a photograph. `no people` is not here: SDXL's text encoders read a negation
# badly, so the people go in the negative (lyrveil.policy.forbidden.PHOTO_NO_PEOPLE_NEGATIVE).
PHOTO_FOCUS_TAGS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "hands": ("close-up of the hands", "first person view", "fingernails"),
        "feet": ("close-up of the feet", "toes"),
        "eyes": ("close-up of the eyes",),
    }
)
PHOTO_NO_PEOPLE_TAGS = ("adult",)
# What a photograph says of a person when no tag names a garment, such as a card with no outfit: the photographic models
# can draw nudity that nobody asked for. A garment is one of lyrveil.policy.forbidden.COVERING_CLOTHES or one of these.
PHOTO_CLOTHED = ("fully clothed",)
SWIMWEAR_TERMS = word_list(
    """
    swimwear, swimsuit, swimsuits, bathing suit, bathing suits, bikini, bikinis, swim briefs, swim trunks, wetsuit,
    wetsuits, sports bra, sports bras, leotard, leotards
    """
)
# The tags of the vocabulary, the framings and the angles that only a Danbooru model reads as meant, with the words a
# photograph uses for them. Every other tag is plain English and stays.
PHOTO_WORDS: Mapping[str, str] = MappingProxyType(
    {
        "portrait": "head and shoulders portrait",
        "upper body": "waist-up shot",
        "cowboy shot": "three-quarter length shot",
        "full body": "full body shot",
        "straight-on": "front view",
        "from side": "side view",
        "from behind": "seen from behind",
        "from above": "high angle shot",
        "from below": "low angle shot",
        "pov": "first person view",
        "dutch angle": "tilted camera angle",
        "looking at viewer": "looking at the camera",
        "hand on own chin": "hand on chin",
        "medium hair": "shoulder-length hair",
        "twintails": "two pigtails",
        "ahoge": "one stray lock of hair",
        "sidelocks": "locks of hair beside the face",
        "tan": "tanned skin",
        "mole": "skin mole",
    }
)
# ADR 0108: how a photograph is said to a model that reads sentences, in the order its card asks for: who it shows,
# with the look and the clothes, then what the person does, the surroundings, the light, the framing and the look of
# the whole. `{}` takes phrases of the prompt joined by ", ".
PHOTO_SENTENCES: Mapping[str, str] = MappingProxyType(
    {
        "opening": "A photograph of {}",
        "detail": "The picture is a {}",
        "pose": "The pose is {}",
        "expression": "The expression is {}",
        "place": "The place is {}",
        "time": "It is {}",
        "light": "The light is {}",
        "things": "The photograph also shows {}",
        "framing": "The framing is {}",
        "look": "The look is {}",
    }
)
# The sentences about people, for one and for more: the first `{}` is one of PHOTO_SUBJECTS, or the phrase with the age
# of the character among others. A name never stands there.
PHOTO_PEOPLE_SENTENCES: Mapping[str, tuple[str, str]] = MappingProxyType(
    {
        "identity": ("{} has {}", "{} have {}"),
        "clothes": ("{} wears {}", "{} wear {}"),
        "shown": ("{} is shown with {}", "{} are shown with {}"),
        "clothed": ("{} is {}", "{} are {}"),
    }
)
# Who those sentences speak of, with the index of its form: a person alone by the word of PHOTO_PEOPLE, then the people
# of a group.
PHOTO_SUBJECTS: Mapping[str, tuple[str, int]] = MappingProxyType(
    {
        "woman": ("She", 0),
        "man": ("He", 0),
        "person": ("They", 1),
        "one of them": ("One of them", 0),
        "that one": ("That person", 0),
        "the other": ("The other person", 0),
        "the others": ("The other people", 1),
        "everyone": ("Everyone", 0),
    }
)
# A photograph of nobody opens with its place and its things, or with the first of these. The second keeps `adult` in
# the prompt, as PHOTO_NO_PEOPLE_TAGS does.
PHOTO_PLACE = "a place"
PHOTO_ANYONE = "Anyone in it is an adult"
# The words of the body that say little alone, in a sentence such as "She has".
PHOTO_SENTENCE_WORDS: Mapping[str, str] = MappingProxyType(
    {
        **PHOTO_WORDS,
        "slim": "a slim build",
        "slender": "a slender build",
        "petite": "a petite build",
        "tall": "a tall build",
        "short": "a short stature",
        "athletic": "an athletic build",
        "toned": "a toned build",
        "muscular": "a muscular build",
        "curvy": "a curvy build",
        "plump": "a plump build",
        "lean": "a lean build",
    }
)

# ADR 0103: sportswear and beachwear whose name holds a word of lyrveil.policy.forbidden.UNDERWEAR_TERMS, written as the
# guard's `normalize` writes text. They are clothes of their own, so they are removed before the check on underwear.
# Swimwear holds no such word and needs no entry.
NOT_UNDERWEAR_PHRASES = word_list("sports bra, sports bras, swim briefs, thong sandals")

# Real people (lyrveil.consistency.likeness, ADR 0105), written as the guard's `normalize` writes text.
#
# Ordinary first names. Alone they name nobody: "sosia di Giulia" passes and "sosia di Giulia Rossi" does not. In a
# photograph a tag that holds one is left out, since it draws nothing: names that are also words of a picture, such as
# `rose`, `marina` or the `peter pan collar`, are not here.
FIRST_NAMES = word_list(
    """
    giulia, sofia, sophia, francesca, federica, elisa, alessia, alessandra, alessandro, valentina, martina, giorgia,
    silvia, elena, laura, anna, maria, paola, sara, sarah, simona, simone, roberta, roberto, cristina, michela,
    michele, ilaria, claudia, claudio, daniela, daniele, barbara, monica, veronica, angela, arianna, camilla,
    beatrice, matilde, ginevra, greta, noemi, rebecca, eleonora, caterina, lucia, teresa, antonella, antonio,
    francesco, lorenzo, matteo, andrea, luca, davide, giovanni, giuseppe, riccardo, federico, tommaso, edoardo,
    gabriele, filippo, niccolo, nicola, stefano, stefania, massimo, fabio, giacomo, pietro, paolo, salvatore, vincenzo,
    emanuele, emanuela, raffaele, raffaella, enrico, alberto, giorgio, sergio, mario, luigi, carlo, diego, leonardo,
    gianluca, gianni, renato, umberto, vittorio, debora, deborah, ludovica, benedetta, carlotta,

    emma, olivia, isabella, charlotte, amelia, emily, abigail, madison, elizabeth, scarlett, natalie, samantha,
    jennifer, jessica, ashley, amanda, melissa, stephanie, nicole, rachel, lauren, megan, hannah, kayla, alexandra,
    alexis, taylor, kimberly, michelle, danielle, courtney, christina, angelina, julia, julie, katherine, catherine,
    kate, katie, linda, susan, karen, nancy, helen, margaret, patricia, sandra, anne, annie,
    chloe, zoe, lucy, ellie, audrey, claire, naomi, penelope, eva, ana, carmen, ingrid, yuki, priya, fatima,
    aisha, leila, natasha, tatiana, svetlana, irina, olga, james, john, robert, michael, william, david, richard,
    joseph, thomas, charles, christopher, daniel, matthew, anthony, steven, stephen, paul, andrew, joshua, kenneth,
    kevin, brian, george, edward, ronald, timothy, jason, jeffrey, ryan, jacob, gary, nicholas, eric, jonathan,
    justin, scott, brandon, benjamin, samuel, gregory, alexander, patrick, dennis, tyler, aaron, jose, adam, nathan,
    henry, zachary, kyle, noah, ethan, jeremy, liam, lucas, oliver, harry, hugo, pablo, pedro, juan, carlos,
    javier, ivan, dmitri, sergei, ahmed, mohamed, muhammad, omar, kenji, hiroshi
    """
)
# A run of capital words that opens or ends with one of these names a place, a relative or a thing.
NOT_A_PERSON = word_list(
    """
    new, san, sant, santa, santo, santi, saint, st, los, las, via, viale, piazza, corso, largo, villa, casa, palazzo,
    castello, castel, monte, lago, ponte, porto, costa, isola, torre, torri, parco, colosseo, fontana, basilica, duomo,
    chiesa, cattedrale, museo, teatro, galleria, stadio, stazione, aeroporto, hotel, bar, caffe, ristorante, studio,
    central, north, south, east, west, lake, mount, hong, buenos, rio, cape, golden, times, grand, great, big, little,
    united, stati, regno, reggio, forte, cinque, dolce, buon, buona, buone, happy, merry, babbo, hello, the, il, la, lo,
    zia, zio, nonna, nonno, mamma, papa, signora, signor, aunt, uncle, grandma, grandpa, mom, mum, dad,
    mia, mio, sua, suo, tua, tuo, nostra, nostro, my, your, his, her, our, their,

    palace, park, street, road, avenue, square, tower, bridge, beach, bay, island, city, castle, garden, gardens,
    house, hall, museum, station, church, cathedral, hill, valley, river
    """
)
# Before the name of a famous person, in a request: the picture is about a work, not about the look of its author, as in
# "mentre ascolti una canzone di Taylor Swift".
WORKS_OF = word_list(
    """
    canzone, canzoni, musica, brano, brani, disco, album, concerto, concerti, playlist, ascolti, ascoltare, ascoltando,
    balli, ballando, canti, cantando, film, serie, libro, libri, biografia, documentario,
    song, songs, music, track, record, concert, concerts, listening, listen, dancing, singing, movie, movies, book,
    books, biography, documentary, watching, reading
    """
)
