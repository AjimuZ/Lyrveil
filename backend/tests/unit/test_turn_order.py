"""Tests of lyrveil/context/turn_order.py: who answers a message of a group, and in which order (T-GRP-05; ADR 0090),
then two at a time in a larger group and the words that call everybody (T-GRP-13; ADR 0120), and whom a member asks
something (T-GRP-16)."""

import pytest

from lyrveil.context.turn_order import (
    EVERYONE_ALONE_FILE,
    EVERYONE_CANCEL_FILE,
    EVERYONE_FILE,
    EVERYONE_OPENERS_FILE,
    asked,
    called,
    calls_everyone,
    in_turn,
    who_answers,
)
from lyrveil.domain.conversations import GroupReplyMode
from lyrveil.memory.request_words import phrases

PAIR = {"d": "Dario", "c": "Chiara"}
THREE = {"n": "Nerea", "i": "Ilario", "t": "Tessa"}
FOUR = {"a": "Alba", "b": "Bruno", "c": "Carla", "d": "Dario"}

EVERYBODY_IT = [
    "Ragazzi, che fate stasera?",
    "Ragazzi che giornata!",
    "Come va, gente?",
    "Ciao ragazze",
    "Raga ci siete?",
    "Buongiorno a tutti!",
    "Allora, ragazzi, si parte?",
    "Ciao a tutte, sono tornata.",
    "Rispondete tutti, per favore.",
    "Come state tutti?",
    "Voglio sapere cosa ne pensa ognuno di voi.",
    "Tutti e tre mi dovete un caffè.",
    "Non ho sentito nessuno oggi. Tutto bene, ragazzi?",
    "E tutti voi dove eravate?",
    # A greeting or a small word stands before the call, and no comma.
    "Ciao ragazzi come state?",
    "Ehi ragazzi che fate stasera?",
    "Allora ragazzi che si fa?",
    "Dai ragazzi rispondete",
    "Ok ragazzi a domani",
    "Ciao gente come va?",
    "Buon Natale ragazzi miei",
    "Ma no ragazzi aspettate un attimo",
    "Rispondetemi tutti!",
    "Ciao a tutti come state?",
    "Tutti, ascoltate.",
    "E a tutti, buon lavoro.",
    "Tutti svegli?",
    "Venite tutti quanti?",
]
SOMEBODY_ELSE_IT = [
    "Ho visto dei ragazzi strani al parco.",
    "I ragazzi del corso mi hanno invitata a cena.",
    "Esco con i ragazzi",
    "Al mare c'era tanta gente",
    "C'è gente, ti richiamo.",
    "Non sopporto la gente",
    "Tutti dicono che domani piove.",
    "Ci riesco a tutti i costi.",
    "Mi scrive a tutte le ore.",
    "Capita a tutti.",
    "Ho finito tutto.",
    "Mia sorella insegna alle ragazze",
    "Gente che urla sotto casa anche oggi.",
    "Non piace a tutti, il mio lavoro.",
    "Che si dice?",
    "Ho risposto a tutti in ufficio",
    "Ho fatto il caffè a tutti",
    "Lo dico sempre a tutti",
    "Mia zia vuole bene a tutti",
    "Ha dato la mano a tutti",
    "Ha fatto gli auguri a tutti",
    "Ho scritto a tutto il gruppo di lavoro",
    "Siamo usciti tutti quanti dopo cena",
    "Gente così non la reggo",
    "Gente come lui non la reggo",
    "Erano tutti pronti alle otto",
    "Ma i ragazzi dove sono?",
    "Ok ci vediamo con i ragazzi domani",
]
EVERYBODY_EN = [
    "Hi everyone!",
    "Everyone, listen to this.",
    "How's it going, guys?",
    "Guys, I'm home.",
    "What do you all think?",
    "Y'all awake?",
    "Good morning, folks",
    "What are you guys doing tonight?",
    "Are you guys at home?",
    "I want an answer from each of you.",
    "Hello to everyone from Rome.",
    "Hey all, quick question.",
    "Is everyone alright?",
    "I miss all of you.",
    "Hey guys what's up?",
    "Hi guys how are you?",
    "Hello everybody how are you?",
    "So guys what's the plan?",
    "Sorry guys I fell asleep",
    "Thank you so much guys that was fun",
    "Ok everyone, see you tomorrow.",
    "See you tomorrow everyone",
    "Listen up everybody",
    "Everyone listen to this",
    "Everybody ready?",
]
SOMEBODY_ELSE_EN = [
    "Everyone knows that already.",
    "I met some guys",
    "The guys at work are nice.",
    "I went out with the guys",
    "He told everyone",
    "Everyone else went home.",
    "Is everyone else gone?",
    "My folks are visiting this weekend.",
    "Don't trust everyone",
    "You all right?",
    "I thought about you all day.",
    "Say hi to everyone from me.",
    "Two guys followed me home.",
    "Nobody called me today.",
    "Everyone called me today",
    "Everybody left early",
    "She invited everyone",
    "Everyone got sick at the office",
    "So everyone went home early",
    "I wrote to the whole group at work",
    "Ok I was with the guys",
]


@pytest.mark.parametrize(
    ("text", "order"),
    [
        ("Dario, ci sei?", ("d",)),
        ("chiara e DARIO, che fate?", ("c", "d")),
        ("Chiara? Chiara! E Dario?", ("c", "d")),
        ("Hai sentito Chiara?", ("c",)),
        ("Che si dice (Dario)?", ("d",)),
        # Not a whole word.
        ("Le dariole di chiarastella.", ("d", "c")),
        ("", ("d", "c")),
    ],
)
def test_the_named_members_answer_in_the_order_of_the_message(text: str, order: tuple[str, ...]) -> None:
    assert who_answers(text, PAIR, None) == order
    # Who opened the round before changes nothing when somebody is named.
    if len(order) == 1:
        assert who_answers(text, PAIR, "d") == order


def test_only_the_names_that_are_there_are_called() -> None:
    assert called("Tessa, chiama NEREA. Tessa?", THREE) == ("t", "n")
    assert called("Che bella serata.", THREE) == ()
    assert called("Ciao Dario", {}) == ()


def test_with_no_name_the_first_word_changes_hands() -> None:
    assert who_answers("Che bella serata.", PAIR, None) == ("d", "c")
    assert who_answers("Che bella serata.", PAIR, "d") == ("c", "d")
    assert who_answers("Che bella serata.", PAIR, "c") == ("d", "c")
    assert who_answers("Che bella serata.", THREE, "n") == ("i", "t", "n")
    assert who_answers("Che bella serata.", THREE, "i") == ("t", "n", "i")
    # Somebody who is not in the chat.
    assert who_answers("Che bella serata.", THREE, "x") == ("n", "i", "t")


def test_a_longer_name_does_not_call_the_shorter_one_and_accents_do_not_matter() -> None:
    names = {"m": "Maria", "g": "Maria Grazia", "z": "Zoè", "o": "D'Alia"}
    assert who_answers("Maria Grazia, vieni?", names, None) == ("g",)
    assert who_answers("Maria, vieni con maria grazia?", names, None) == ("m", "g")
    assert who_answers("zoe, e tu?", names, None) == ("z",)
    assert who_answers("E D\u2019Alia che dice?", names, None) == ("o",)


def test_two_at_a_time_the_words_go_round_and_the_last_writer_goes_on() -> None:
    last_wrote: dict[str, int] = {}
    rounds = []
    for number in range(1, 5):
        answer = who_answers("Che bella serata.", FOUR, None, mode="some", last_wrote=last_wrote)
        last_wrote |= {member: number * 10 + place for place, member in enumerate(answer)}
        rounds.append(answer)
    assert rounds == [("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")]


def test_everybody_has_a_place_in_the_order_of_a_larger_group() -> None:
    # Bruno wrote last. Alba and Dario have never written, so they come before Carla, in the order of the chat.
    assert in_turn(FOUR, None, "some", {"c": 3, "b": 8}) == ("b", "a", "d", "c")
    assert in_turn(FOUR, "d", "some") == ("a", "b", "c", "d")
    # Somebody who has left wrote last.
    assert in_turn(FOUR, None, "some", {"x": 9, "c": 3}) == ("c", "a", "b", "d")
    assert in_turn(FOUR, "b", "all", {"a": 9}) == ("c", "d", "a", "b")
    assert in_turn({}, None, "some", {"x": 9}) == ()


@pytest.mark.parametrize("mode", ["all", "some"])
def test_a_name_wins_over_the_rule_of_the_chat_and_over_the_words_for_everybody(mode: GroupReplyMode) -> None:
    last_wrote = {"a": 5, "b": 6}
    assert who_answers("Dario, tu che dici?", FOUR, "a", mode=mode, last_wrote=last_wrote) == ("d",)
    assert who_answers("Ragazzi, dov'è Carla?", FOUR, "a", mode=mode, last_wrote=last_wrote, language="it") == ("c",)
    three = who_answers("Dario, Alba e Carla: chi viene?", FOUR, "a", mode=mode, last_wrote=last_wrote)
    assert three == ("d", "a", "c")
    # A member that already waits is named all the same: the caller adds only those that do not wait yet.
    assert who_answers("E Dario?", FOUR, "a", mode=mode, last_wrote=last_wrote, waiting={"a"}) == ("d",)


def test_the_words_for_everybody_and_a_note_without_its_text_call_the_whole_group() -> None:
    last_wrote = {"a": 5, "b": 6}
    everybody = ("b", "c", "d", "a")
    for text in ("Ciao ragazzi!", "", "  "):
        assert who_answers(text, FOUR, None, mode="some", last_wrote=last_wrote, language="it") == everybody
        assert who_answers(text, FOUR, None, mode="some", last_wrote=last_wrote, waiting={"a"}) == everybody


def test_a_message_that_joins_a_reply_and_names_nobody_calls_nobody_else_two_at_a_time() -> None:
    assert who_answers("E poi?", FOUR, None, mode="some", last_wrote={"a": 5}, waiting={"c"}) == ()
    assert who_answers("E poi?", FOUR, "a", mode="all", waiting={"c"}) == ("b", "c", "d", "a")


def test_a_group_of_two_that_keeps_its_rule_answers_as_before() -> None:
    for text in ("Che bella serata.", "Ciao ragazzi!", ""):
        for opener, order in ((None, ("d", "c")), ("d", ("c", "d")), ("c", ("d", "c"))):
            assert who_answers(text, PAIR, opener, last_wrote={"d": 4, "c": 5}, language="it") == order


@pytest.mark.parametrize(
    ("text", "member"),
    [
        ("Tessa, tu che ne pensi?", "t"),
        ("Io resto a casa. E tu, TESSA?", "t"),
        ("Tessa arriva dopo. Nerea, tu a che ora?", "n"),
        ("Non so\nilario tu lo sai?", "i"),
        ("Ilario, Nerea, venite?", "i"),
        ("*sbadiglia* E tu, Nerea?! 😊", "n"),
        # The question that names the user leaves the next one to the member.
        ("Marco, come stai? Nerea, tu lo sapevi?", "n"),
        # Only the meaning would tell that this one is not for Tessa.
        ("Hai sentito Tessa?", "t"),
    ],
)
def test_a_member_asks_the_first_one_that_a_question_names(text: str, member: str) -> None:
    assert asked(text, THREE, "Marco Aurelio") == member


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Che bella serata!",
        "Tessa, vieni.",
        "Tessa arriva dopo. Tu a che ora?",
        "Marco, hai sentito Tessa?",
        "Tessa lo sa. E tu, Marco Aurelio, lo dici a Tessa?",
        'Mi ha scritto "Tessa, vieni?" e basta.',
        "Mi ha chiesto «Tessa, vieni?»",
        "Contessa, ci sei?",
    ],
)
def test_what_is_no_question_to_a_member_asks_nobody(text: str) -> None:
    assert asked(text, THREE, "Marco Aurelio") is None


def test_the_longest_name_tells_a_member_from_the_user() -> None:
    assert asked("Maria Grazia, vieni?", {"g": "Grazia"}, "Maria Grazia") is None
    assert asked("Maria Grazia, vieni?", {"g": "Maria Grazia"}, "Maria") == "g"
    assert asked("Maria, vieni?", {"g": "Maria Grazia"}, "Maria") is None
    assert asked("Tessa, vieni?", THREE, "") == "t"
    assert asked("Tessa, vieni?", {}, "Marco") is None


@pytest.mark.parametrize("text", EVERYBODY_IT + EVERYBODY_EN)
def test_the_words_that_call_everybody(text: str) -> None:
    # The user writes in any language, whatever the one of the chat is (ADR 0065).
    for language in ("it", "en", "de", None):
        assert calls_everyone(text, language), language


@pytest.mark.parametrize("text", ["", "?!", *SOMEBODY_ELSE_IT, *SOMEBODY_ELSE_EN])
def test_the_same_words_about_somebody_else_call_nobody(text: str) -> None:
    for language in ("it", "en", "de", None):
        assert not calls_everyone(text, language), language


@pytest.mark.parametrize("language", ["it", "en"])
def test_each_language_has_every_list(language: str) -> None:
    calls, cancel = phrases(language, EVERYONE_FILE), phrases(language, EVERYONE_CANCEL_FILE)
    alone, openers = phrases(language, EVERYONE_ALONE_FILE), phrases(language, EVERYONE_OPENERS_FILE)
    assert all((calls, cancel, alone, openers))
    # No phrase says two things. "dai" is both a cancel and what may stand before a call, but only at the start.
    assert not calls & alone
    assert not (calls | alone) & (cancel | openers)
