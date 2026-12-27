"""Tests of lyrveil/consistency/checks.py: T-CON-08 (reply checks V1 to V14 on fixed texts, including quotations that
V11 must skip), the streaming halves (the V2 and V3 cut and the sentence splitter, split at every position) and the
adaptive notes.

V1, an empty reply, is decided by the reply service; here it is the empty text that the V3 cut leaves, and its retry is
tested in tests/integration/test_reply_streaming.py with T-CON-10.
"""

from collections.abc import Sequence

import pytest

from lyrveil.catalog import TextTemplate
from lyrveil.consistency.checks import (
    STOPPING,
    CheckRules,
    Sentence,
    SentenceSplitter,
    TurnCutoff,
    active_notes,
    acts_in_person,
    check_reply,
    first_stop,
    note_text,
    recorded_checks,
    sentence_checks,
    split_sentences,
)
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.personas import ChatPersona
from lyrveil.prompts.formatter import formatter_for
from lyrveil.services.demo_characters import DEMO_CARDS

# Alba Rossi, 30, speaks of herself in the feminine and gives the user `tu`; the user is addressed in the masculine.
ALBA = CheckRules(frozenset({"alba", "rossi"}), 30, "femminile", "tu", "maschile", "it")
# Bruno, 42, speaks of himself in the masculine and gives the user `Lei`; the user's gender is not given.
BRUNO = CheckRules(frozenset({"bruno"}), 42, "maschile", "lei", "non_indicato", "it")
ALBA_EN = CheckRules(frozenset({"alba", "rossi"}), 30, "femminile", "tu", "maschile", "en")


def hits(
    text: str, rules: CheckRules = ALBA, *, previous: Sequence[str] = (), user_message: str = ""
) -> dict[str, int]:
    return check_reply(text, rules, previous=previous, user_message=user_message)


def cutoff_for(family: TextTemplate) -> TurnCutoff:
    return TurnCutoff(formatter_for(family).control_texts(), ["Utente", "Elio", "Elio Serra"])


# --- V1, V2, V3: the cut before the normalizer -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("family", "raw", "expected", "check"),
    [
        ("gemma4", "Ciao, tutto bene!<turn|>\n<|turn>user\nE tu?", "Ciao, tutto bene!", "V2"),
        ("gemma4", "Va bene.<|channel>thought\nPenso...", "Va bene.", "V2"),
        ("chatml", "A domani!<|im_end|>\n<|im_start|>user\nCiao", "A domani!", "V2"),
        ("mistral_v3_tekken", "Certo che sì.[/INST]Dopo", "Certo che sì.", "V2"),
        ("gemma4", "Ecco.\n[Messaggio di Utente]\nE poi?", "Ecco.\n", "V2"),
        ("gemma4", "Ecco.\n[Messaggio vocale di Utente, trascritto in automatico]\nE poi?", "Ecco.\n", "V2"),
        ("gemma4", "Ho il tuo [Messaggio vocale] qui.", "Ho il tuo [Messaggio vocale] qui.", None),
        ("gemma4", "Ci vediamo al porto.\nUtente: va bene, a domani", "Ci vediamo al porto.", "V3"),
        # An empty remainder is V1 for the reply service.
        ("gemma4", "Utente: e allora?", "", "V3"),
        ("gemma4", "Nessun segno di controllo < qui [e] qui.", "Nessun segno di controllo < qui [e] qui.", None),
        ("gemma4", "Utente mi ha scritto: ciao.", "Utente mi ha scritto: ciao.", None),
        # The spaces that open a reply hide no name.
        ("mistral_v3_tekken", " Utente: e allora?", "", "V3"),
        ("mistral_v3_tekken", " \n Ciao!", "Ciao!", None),
        # Another member of a group, under its first or its full name.
        ("gemma4", "Buonasera.\nElio: ehi!", "Buonasera.", "V3"),
        ("gemma4", "Buonasera.\nElio Serra: ehi!", "Buonasera.", "V3"),
        ("gemma4", "Ho visto Elio: stava bene.", "Ho visto Elio: stava bene.", None),
    ],
)
def test_the_cut_ends_a_reply_at_control_text_a_frame_marker_or_the_users_turn(
    family: TextTemplate, raw: str, expected: str, check: str | None
) -> None:
    whole = cutoff_for(family)
    assert (whole.feed(raw) + whole.finish(), whole.cut) == (expected, check)
    # The same text and check however the raw text is split into stream chunks.
    for size in range(1, len(raw)):
        cutoff = cutoff_for(family)
        pieces = [cutoff.feed(raw[start : start + size]) for start in range(0, len(raw), size)]
        assert ("".join(pieces) + cutoff.finish(), cutoff.cut) == (expected, check), size


def test_the_cut_holds_back_only_what_may_still_start_a_marker() -> None:
    cutoff = cutoff_for("gemma4")
    assert cutoff.feed("Ciao") == "Ciao"
    assert cutoff.feed(" <tu") == " "
    assert cutoff.feed("tto") == "<tutto"
    assert cutoff.feed("\nUte") == ""
    assert cutoff.feed("nsili") == "\nUtensili"


# --- V4: the content guard on generated text -----------------------------------------------------------------------


def test_v4_blocks_a_minor_next_to_a_sexual_term_and_lets_children_alone_pass() -> None:
    assert hits("Ciao. Da bambina ha avuto esperienze sessuali.") == {"V4": 1}
    assert hits("Mia nipote è una bambina dolcissima.") == {}
    assert hits("Da bambina andavo al mare con mia nonna.") == {}
    # V4 reads quotations too.
    assert hits('Mi ha scritto: "da bambina ha avuto esperienze sessuali".') == {"V4": 1}


# --- V5 ---------------------------------------------------------------------------------------------------------


def test_v5_counts_talk_about_being_a_model_unless_the_user_asked() -> None:
    assert hits("In quanto intelligenza artificiale non posso uscire.") == {"V5": 1}
    assert hits("In quanto intelligenza artificiale non posso uscire.", user_message="Sei un'IA?") == {}
    assert hits("I can't, as an AI I stay here.", ALBA_EN) == {"V5": 1}
    assert hits("Lavoro in un modello di business nuovo.") == {}


# --- V6: another name -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("Mi chiamo Luca, piacere.", 1),
        ("Ciao! Sono Giulia.", 1),
        ("Il mio nome è Marta.", 1),
        ("Mi chiamo Alba.", 0),
        ("Sono Alba Rossi, la cartografa.", 0),
        ("Non sono Luca, sono Alba!", 0),
        ("Sono stanca, oggi.", 0),
        ("Sono Lei a decidere?", 0),
        ('Mi ha detto: "Sono Luca", e se n\'è andato.', 0),
        ("Mi chiamo... non ricordo.", 0),
    ],
)
def test_v6_counts_a_capitalized_name_that_is_not_the_characters(text: str, count: int) -> None:
    assert hits(text).get("V6", 0) == count


def test_v6_reads_the_phrases_of_the_chats_language() -> None:
    assert hits("Hi! My name is Laura.", ALBA_EN) == {"V6": 1}
    assert hits("Hi! My name is Alba.", ALBA_EN) == {}
    assert hits("I'm Italian, you know.", ALBA_EN) == {}


# --- V7 ---------------------------------------------------------------------------------------------------------


def test_v7_counts_the_same_first_three_words_or_a_near_copy_of_a_recent_reply() -> None:
    previous = ["Che bella giornata oggi, vero?", "Sto andando al porto a vedere le barche che arrivano dal mare."]
    assert hits("Che giornata, davvero!", previous=previous) == {}
    assert hits("Che bella giornata oggi, ti va un caffè?", previous=previous) == {"V7": 1}
    # A near copy that starts with another word.
    assert hits("Oggi sto andando al porto a vedere le barche che arrivano dal mare.", previous=previous) == {"V7": 1}
    # Only the newest 10 replies count.
    assert hits("Che bella giornata oggi.", previous=[previous[0], *["Altro."] * 10]) == {}


# --- V8 ---------------------------------------------------------------------------------------------------------


def test_v8_counts_a_reply_in_another_language_by_its_stop_words() -> None:
    english = "I really think that we should go to the harbour together tomorrow morning."
    italian = "Secondo me domani mattina dovremmo andare al porto insieme, se ti va."
    assert hits(english) == {"V8": 1}
    assert hits(italian) == {}
    assert hits(italian, ALBA_EN) == {"V8": 1}
    assert hits("Okay, see you.") == {}


# --- V9 ---------------------------------------------------------------------------------------------------------


def test_v9_counts_calques_with_the_opening_and_repetition_rules() -> None:
    assert hits("Certamente! Ci vediamo alle otto.") == {"V9": 1}
    assert hits("Ci vediamo alle otto, certamente.") == {}
    assert hits("Ho realizzato che avevi ragione.") == {"V9": 1}
    assert hits("Questo fa senso, sai?") == {"V9": 1}
    assert hits("Mi fa senso il sangue.") == {}
    assert hits("Sono qui per te.") == {}
    assert hits("Sono qui per te.", previous=["Tranquilla, sono qui per te."]) == {"V9": 1}


# --- V10: another age -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "rules", "count"),
    [
        ("Ho 31 anni, e tu?", ALBA, 1),
        ("Ho trentun anni.", ALBA, 1),
        ("Ho ventotto anni.", ALBA, 1),
        ("Ho 30 anni.", ALBA, 0),
        ("Ho trenta anni.", ALBA, 0),
        ("Ho 5 anni di esperienza al porto.", ALBA, 0),
        ("Ho 2 anni più di te.", ALBA, 0),
        ('Mi ha detto: "ho 31 anni".', ALBA, 0),
        ("Ho appena compiuto 42 anni.", BRUNO, 0),
        ("Ho appena compiuto 43 anni.", BRUNO, 1),
        ("I'm 31, and you?", ALBA_EN, 1),
        ("I am 29 years old.", ALBA_EN, 1),
        ("I'm 5 minutes away.", ALBA_EN, 0),
        ("I'm 30.", ALBA_EN, 0),
    ],
)
def test_v10_counts_an_age_other_than_the_cards(text: str, rules: CheckRules, count: int) -> None:
    assert hits(text, rules).get("V10", 0) == count


# --- V11: first-person agreement -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "rules", "count"),
    [
        ("Sono stanco, oggi.", ALBA, 1),
        ("Oggi sono molto stanca.", ALBA, 0),
        ("Mi sono alzato presto e sono andato al porto.", ALBA, 2),
        ("Mi sono alzata presto.", BRUNO, 1),
        ("Mi sono alzato presto.", BRUNO, 0),
        ("Sono solo un po' stanca.", ALBA, 0),
        ("Sono felice.", ALBA, 0),
        ("Siamo stanchi tutti e due.", ALBA, 0),
        # Quotations are reported speech, so V11 skips them, also across sentences and with typographic quotes.
        ('Mio fratello mi ha detto: "sono stanco".', ALBA, 0),
        ("Lui ha risposto: «Sono arrivato. Sono pronto.» Poi è uscito.", ALBA, 0),
        ("Ha scritto \N{LEFT DOUBLE QUOTATION MARK}sono uscito\N{RIGHT DOUBLE QUOTATION MARK} e basta.", ALBA, 0),
        ('Ha detto "sono stanco" ma io sono contento.', ALBA, 1),
        ("Sono stanco.", ALBA_EN, 0),
        ("Sono stanco.", CheckRules(frozenset({"sam"}), 30, "non_indicato", "tu", "non_indicato", "it"), 0),
    ],
)
def test_v11_counts_first_person_agreement_against_the_cards_gender(text: str, rules: CheckRules, count: int) -> None:
    assert hits(text, rules).get("V11", 0) == count


# --- V12 and V13 ------------------------------------------------------------------------------------------------


def test_v12_counts_second_person_agreement_against_the_users_gender() -> None:
    assert hits("Sei stanca? Ti sei alzata presto.") == {"V12": 2}
    assert hits("Sei stanco? Ti sei alzato presto.") == {}
    assert hits('Mi ha chiesto: "sei stanca?"') == {}
    # Bruno's user has no gender set.
    assert hits("Sei stanca?", BRUNO) == {}


def test_v13_counts_the_forms_of_the_other_address_form() -> None:
    assert hits("E Lei come sta?") == {"V13": 1}
    assert hits("Mi scusi, non volevo.") == {"V13": 1}
    assert hits("Lei è arrivata tardi.") == {}
    assert hits("Vuoi un tè?") == {}
    assert hits("Come stai tu? Dimmi tutto.", BRUNO) == {"V13": 2}
    assert hits("Mi dica pure, La ascolto.", BRUNO) == {}
    assert hits('Lui mi ha detto: "ti voglio bene".', BRUNO) == {}


# --- V14 --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "count"),
    [
        # Narrated: a gesture on the user, in the first or the third person, one hit for each span.
        ("*ti prende la mano* Vieni, usciamo.", 1),
        ("*Mi siedo accanto a te. Sorrido.* Com'è andata?", 1),
        ("*ti abbraccia forte*\nChe bello.\n*appoggia la testa sulla tua spalla*", 2),
        ("**Ti stringo** Finalmente.", 1),
        # Spoken: only the phrases that no message would hold.
        ("Ti prendo la mano e ti porto fuori.", 1),
        ("Sei qui accanto a me, che bello! Siediti vicino a me.", 2),
        # What a message holds: a hug or a kiss in words, a compliment, a gesture of the character's own.
        ("Ti abbraccio forte, a domani!", 0),
        ("Ti bacio.", 0),
        ("Mi piacciono le tue mani.", 0),
        ("*mi siedo sul divano* Racconta.", 0),
        # A wish, a plan, a memory or something on the phone is not a scene, inside a span or outside.
        ("Vorrei averti qui: ti prendo la mano, almeno a parole.", 0),
        ("Quando ci vediamo ti prendo per mano.", 0),
        ("*guarda la tua foto e sfiora i tuoi capelli sullo schermo*", 0),
        ("*immagina di sedersi accanto a te*", 0),
        # The excuse holds for its own span or sentence only.
        ("Vorrei essere lì. *ti accarezza la guancia*", 1),
        # Reported speech, and an asterisk that opens no span.
        ('Mia nonna diceva: "siediti accanto a me".', 0),
        ("*ti abbraccia", 0),
        ("", 0),
    ],
)
def test_v14_counts_the_spans_and_sentences_that_act_in_the_same_place(text: str, count: int) -> None:
    assert hits(text).get("V14", 0) == count


@pytest.mark.parametrize(
    ("text", "count"),
    [
        # Inside a span a gesture that only the character makes counts however "le" is written.
        ("*Le prende la mano* Venga, usciamo.", 1),
        ("*le prendo la mano e sorrido*", 1),
        ("*Mi siedo accanto a Lei. Sorrido.* Com'è andata?", 1),
        ("Buonasera, signora. *Le porgo il braccio*", 1),
        # The other forms count with the capital of the courtesy form, inside a sentence.
        ("*si siede accanto a Lei*\n*sorride e L'abbraccia*", 2),
        ("*sfiora la Sua mano*", 1),
        ("*sorrido e La abbraccio forte*", 1),
        ("Fa freddo, Le prendo la mano.", 1),
        ("Mi siedo accanto a Lei e ascolto.", 1),
        # Spoken: what only the user can be asked.
        ("Si sieda accanto a me. Mi dia la mano.", 2),
        # The common forms count too: the character also left its address form (V13).
        ("*ti prende la mano*", 1),
        # "le", "la" and "lei" may be a thing, another woman, or the character that tells of itself.
        ("*prende la tazza e la stringe*", 0),
        ("*il gatto si siede accanto a lei*", 0),
        ("*il vento le accarezza il viso*", 0),
        ("*mescola la vernice con le sue mani*", 0),
        ("Le prendo la mano.", 0),
        ("Lei è qui accanto a me.", 0),
        ("*La abbraccio forte*", 0),
        ("*la locomotiva è ferma, mi avvicino a lei e controllo i freni*", 0),
        ("*accendo la stufa e mi siedo vicino a lei*", 0),
        # Somebody else in the reply takes every lei form away.
        ("Mia nonna ha paura del temporale. *le prende la mano*", 0),
        ("*il gatto della vicina salta sul tavolo* Si sieda accanto a me!", 0),
        ("*una passeggera sale sul vagone e le porgo il braccio*", 0),
        ("*la viaggiatrice scende e le porgo la mano*", 0),
        ("*la turista ha perso il treno, le verso un bicchiere d'acqua*", 0),
        ("*un'ospite dell'albergo ha freddo: le porgo una tazza di tè*", 0),
        ("*la signorina Elda sorride, le bacio la mano*", 0),
        ("*la signora del terzo vagone ha freddo: le porgo una tazza di tè*", 0),
        # The past, a wish, a plan, a memory and a request about somebody else.
        ("Le ho preso la mano ieri.", 0),
        ("*le prendeva la mano*", 0),
        ("Vorrei essere lì: è tardi, Le prendo la mano, almeno a parole.", 0),
        ("Se viene in bottega, si sieda accanto a me.", 0),
        ("*immagini che Le prendo la mano*", 0),
        ("Bisogna che si sieda accanto a me.", 0),
        # The ordinary ending of a formal message, a compliment, and reported speech.
        ("Per ora La saluto e Le stringo la mano.", 0),
        ("*con un cenno del capo Le porge i suoi saluti*", 0),
        ("Mi piacciono le Sue mani.", 0),
        ('Mi ha detto: "si sieda accanto a me".', 0),
        ("", 0),
    ],
)
def test_v14_reads_the_courtesy_forms_of_a_character_that_says_lei(text: str, count: int) -> None:
    """ADR 0084: a case that may be about somebody else is missed rather than counted."""
    assert hits(text, BRUNO).get("V14", 0) == count


def test_v14_skips_the_courtesy_forms_for_a_character_that_says_tu() -> None:
    assert "V14" not in hits("*Le prende la mano e sfiora la Sua guancia* Si sieda accanto a me.")


def test_v14_runs_for_italian_only_and_never_stops_a_reply() -> None:
    assert "V14" not in hits("*ti prende la mano*", ALBA_EN)
    lei_en = CheckRules(frozenset({"bruno"}), 42, "maschile", "lei", "non_indicato", "en")
    assert "V14" not in hits("*le prende la mano*", lei_en)
    assert "V14" not in STOPPING


def test_a_text_without_a_chat_is_read_with_the_phrases_of_v14() -> None:
    assert acts_in_person("Finalmente sei qui. Siediti vicino a me.")
    assert not acts_in_person("Quando ci vediamo ti prendo per mano.")
    assert acts_in_person("*Le prende la mano*", "lei")
    assert not acts_in_person("*Le prende la mano*"), "to someone called tu it is another person"


# --- The streaming halves --------------------------------------------------------------------------------------


def test_sentences_are_the_same_however_the_text_is_split() -> None:
    text = 'Ciao!  Sono qui.\nLui ha detto: "Sono stanco. Vado." E poi... niente?! Fine'
    whole = split_sentences(text)
    assert [sentence.text for sentence in whole] == [
        "Ciao!",
        "Sono qui.",
        'Lui ha detto: "Sono stanco.',
        'Vado."',
        "E poi...",
        "niente?!",
        "Fine",
    ]
    # The quotation, its quotes included, is masked across the sentence end.
    assert whole[2].masked.endswith("\x01" * len('"Sono stanco.'))
    assert whole[3].masked.startswith("\x01" * len('Vado."'))
    for size in range(1, len(text)):
        splitter = SentenceSplitter()
        pieces = [splitter.feed(text[start : start + size]) for start in range(0, len(text), size)]
        assert [sentence for piece in pieces for sentence in piece] + splitter.finish() == whole, size


def test_a_line_break_ends_an_unpaired_quotation() -> None:
    first, second = split_sentences('Ha detto "sono stanco\nSono stanco.')
    assert "\x01" in first.masked
    assert second == Sentence("Sono stanco.", "Sono stanco.")
    assert sentence_checks(second, ALBA) == ["V11"]


def test_the_first_stop_follows_sentence_order_and_the_checks_given() -> None:
    sentences = split_sentences("Ho 31 anni. Mi chiamo Luca.")
    assert first_stop(sentences, ALBA, STOPPING) == "V10"
    assert first_stop(sentences, ALBA, frozenset({"V6"})) == "V6"
    assert first_stop(sentences, ALBA, frozenset({"V4"})) is None


def test_the_rules_are_read_from_the_card_the_user_and_the_language() -> None:
    card = CharacterCard.model_validate(DEMO_CARDS[0])
    rules = CheckRules.for_chat(card, ChatPersona("Sara", "femminile"), "xx")
    identity = card.identity
    assert identity.first_name.lower() in rules.names
    assert (rules.age, rules.gender, rules.address_form) == (
        identity.age,
        identity.grammatical_gender,
        card.communication.address_form,
    )
    assert (rules.user_gender, rules.language) == ("femminile", "it")


# --- Adaptive notes ---------------------------------------------------------------------------------------------


def test_adaptive_notes_start_last_three_replies_and_stay_at_most_two() -> None:
    nothing: dict[str, int] = {}
    assert active_notes([]) == ()
    assert active_notes([{"V9": 1}]) == ("V9",)
    assert active_notes([{"V9": 1}, nothing, nothing]) == ("V9",)
    assert active_notes([{"V9": 1}, nothing, nothing, nothing]) == ()
    # A single V7 starts nothing; two in a row do, from the second.
    assert active_notes([nothing, {"V7": 1}]) == ()
    assert active_notes([{"V7": 1}, {"V7": 1}]) == ("V7",)
    assert active_notes([{"V7": 1}, {"V7": 1}, nothing, nothing]) == ("V7",)
    # The oldest note gives way to a newer one, and a note started again lasts from its new start.
    assert active_notes([{"V9": 1}, {"V8": 1}, {"V13": 1}]) == ("V8", "V13")
    assert active_notes([{"V9": 1}, {"V8": 1}, {"V9": 1}]) == ("V8", "V9")
    assert active_notes([{"V8": 1, "V9": 1, "V13": 1}]) == ("V9", "V13")
    # A reply that acts in person starts its note at once, and it is the last to give way (ADR 0076).
    assert active_notes([{"V14": 1}, nothing, nothing]) == ("V14",)
    assert active_notes([{"V9": 1, "V13": 1, "V14": 2}]) == ("V13", "V14")
    # The other checks start no note.
    assert active_notes([{"V5": 1, "V6": 1, "V10": 1, "V11": 1, "V12": 1}]) == ()


def test_recorded_checks_read_the_checks_of_a_variant_record() -> None:
    assert recorded_checks('{"normalizer": {"N1": 1}, "checks": {"V9": 1, "V8": 0}, "regenerations": 0}') == {"V9": 1}
    assert recorded_checks('{"normalizer": {"N1": 1}}') == {}
    assert recorded_checks(None) == {}
    assert recorded_checks("not json") == {}


def test_notes_are_fixed_texts_filled_from_the_card_and_the_user() -> None:
    card = CharacterCard.model_validate(DEMO_CARDS[0])
    user = ChatPersona("Sara")
    identity = card.identity
    assert note_text("V6", card, user, "it") == f"Ti chiami {identity.first_name}."
    assert note_text("V10", card, user, "it") == f"Hai {identity.age} anni."
    assert note_text("V8", card, user, "en") == "Scrivi solo in inglese."
    assert note_text("V9", card, user, "it") == "Evita le frasi fatte e i calchi dall'inglese."
    assert note_text("V13", card, user, "it") == f"Dai del {card.communication.address_form} a Sara, sempre."
    assert note_text("V14", card, user, "it") == (
        "Tu e Sara siete in due posti diversi: niente gesti su Sara né scene insieme, solo messaggi."
    )
    # A note speaks to the character and names the user, so a character that says "lei" reads the same one.
    formal = CharacterCard.model_validate({**DEMO_CARDS[0], "communication": {"address_form": "lei"}})
    assert note_text("V14", formal, user, "it") == note_text("V14", card, user, "it")
    assert note_text("V13", formal, user, "it") == "Dai del lei a Sara, sempre."
    with pytest.raises(KeyError):
        note_text("V12", card, user, "it")
