"""T-IMG-03: the request detector on at least 50 positive and 50 negative phrases (docs/image-generation.md, Manual
mode), and its view rule (ADR 0069) on the everyday phrases that ask for a picture without naming it."""

import pytest

from lyrveil.images.request_detector import detect_image_request, detect_image_request_any

POSITIVE = [
    "Mandami una foto!",
    "Mandami una foto di te al porto",
    "Ciao Nerea, mandami una tua foto",
    "Inviami un selfie",
    "Per favore inviami una fotografia",
    "Fammi vedere una foto",
    "Fammi vedere un'immagine del mercato",
    "Mostrami un ritratto",
    "Mostrami il tuo disegno",
    "Disegna un ritratto di te",
    "Disegnami un paesaggio, uno schizzo veloce",
    "Genera un'immagine del porto al tramonto",
    "Generami un'illustrazione della mappa",
    "Crea un'immagine della nostra scena",
    "Creami un disegno",
    "Fammi una foto",
    "Scatta una foto al tramonto",
    "Scatta un selfie",
    "MANDAMI UNA FOTO",
    "mandami una foto",
    "Mandami   una\tfoto",
    "Dai, mandami una foto di quando eri al mare",
    "Ti prego, fammi vedere il tuo ritratto",
    "Ora disegna un" + chr(0x2019) + "illustrazione del faro",
    "Adesso crea un'immagine della stanza",
    "Ok, scatta un selfie con il cappello",
    "Mostrami una foto della tua stanza",
    "Mandami delle foto",
    "Mandami due selfie",
    "Disegnami degli schizzi del villaggio",
    "Mostrami le immagini del viaggio",
    "Inviami le fotografie dell'altra sera",
    "Creami tre illustrazioni",
    "Genera dei ritratti di noi due",
    "Fammi vedere i tuoi disegni",
    "Ehi, mandami una foto stasera",
    "Mandami una foto adesso, per favore",
    "Quando puoi, mandami una foto",
    "Mandami, per favore, una foto",
    "Se puoi mandami una foto",
    "Scatta una foto e mandamela",
    "Disegna un ritratto del tuo capitano",
    "Mostrami un disegno del tuo quaderno",
    "Crea un'illustrazione per la copertina",
    "Genera un ritratto realistico di te",
    "Fammi un selfie",
    "Mandami una foto del tuo gatto. Poi parliamo",
    "Come stai? Mandami una foto",
    "Sto aspettando: mandami una foto",
    "Inviami un'immagine appena puoi",
    "Mostrami una tua foto da bambina",
    "Mandami una sua fotografia",
    "Disegna una bella illustrazione del bosco incantato",
    "Per piacere mostrami un'illustrazione",
    "Mandami un'altra foto",
    "Ciao! Fammi vedere uno schizzo",
    "Scatta una fotografia del tramonto dalla finestra",
    "Su, creami un disegno",
    "Perché non dormi? Mandami una foto",
    "Mi mandi una foto?",
    "Nerea, per favore mandami un tuo selfie",
    "Puoi mandarmi una foto della bottega?",
    "Mi manderesti un selfie?",
    "Potresti inviarmi un'immagine del porto?",
    "Scattati un selfie e mandamelo",
    # Seen missed in a real chat on 2026-12-16: the plain forms, "fare" with an article, a wish, and the nouns
    # "fotina" and "scatto".
    "Mi invieresti una foto?",
    "Manda una foto",
    "Mandi un selfie?",
    "Inviami subito, ti prego, una bella foto di te",
    "Puoi mostrarmi una foto di te?",
    "Mi mostri una tua foto?",
    "Fai un selfie e mandamelo",
    "Fatti un selfie davanti allo specchio",
    "Mi fai una foto?",
    "Mi faresti vedere una tua foto?",
    "Puoi farti una foto e mandarmela?",
    "Voglio una foto di te in costume da bagno",
    "Vorrei una tua foto in pigiama",
    "Voglio vedere una tua foto",
    "Vorrei vedere un selfie di te adesso",
    "Adesso voglio che mi mandi una foto di te sul letto",
    "Vorrei che ti facessi un selfie",
    "Mandami una fotina",
    "Fammi uno scatto in giardino",
    # A wish for a new image asks for it: until 2026-12-16 this was a negative case.
    "Vorrei una foto",
    # To more than one character, in a group.
    "Mandatemi una vostra foto",
    "Ragazze, mi mandate un selfie?",
    "Potete mandarmi una foto?",
    "Mi fate vedere una foto del giardino?",
    "Fatevi un selfie",
    "Fatemi vedere un disegno",
]

NEGATIVE = [
    "Non mandarmi foto",
    "Non mandatemi foto",
    "Voi mi mandate sempre foto",
    "Mandatemi un messaggio",
    "Domani mi fate vedere la foto?",
    "Non mandarmi più immagini",
    "Ti ho mandato una foto",
    "Che bella foto!",
    "Ho visto una foto bellissima",
    "La foto che mi hai mandato è splendida",
    "Non mi mandare nessuna foto",
    "Mandami un messaggio",
    "Mostrami la mappa",
    "Disegna una linea retta",
    "Crea una lista della spesa",
    "Genera un numero a caso",
    "Scatta, andiamo!",
    "Fammi sapere domani",
    "Fammi un favore",
    "Lei crea immagini bellissime",
    "Chi disegna ritratti qui?",
    "Marco non crea mai immagini",
    "Non crea immagini da anni",
    "Non disegna ritratti da anni",
    "Se genera un'immagine ci avvisa",
    "Quando crea un disegno sorride",
    "Mentre disegna un ritratto canta",
    "Ho una foto del porto",
    "Mi piace il tuo ritratto",
    "Quella foto mi ha fatto ridere",
    "Ieri ho scattato una foto",
    "Hai creato un disegno?",
    "Ha disegnato un ritratto",
    "Il selfie è venuto bene",
    "Ciao, come stai?",
    "Che disegno meraviglioso",
    "Un'immagine vale più di mille parole",
    "Ho fatto una foto",
    "Mi ha mandato un ritratto",
    "Mostrami la mappa del porto, la strada, il faro, la piazza e il molo con una foto",
    "Disegna a lungo senza mai fermarti nel giardino di casa tua la foto",
    "Il fotografo lavora tutto il giorno",
    "Mandami un messaggio. Ho una foto.",
    "Mostrami la strada. La foto è sul tavolo.",
    "Ti ho detto di non mandarmi immagini",
    "Domani mi fai vedere la foto?",
    "Hai mandato la foto?",
    "Sto creando un disegno",
    "Abbiamo creato un ritratto",
    "Lui scatta foto bellissime",
    "Come crea un disegno così bello?",
    "Non so se mi mandi una foto",
    "Mai e poi mai mandami una foto",
    "Nessuna foto mi piace quanto questa",
    "Oggi il mare era calmo",
    "Che ne dici di un disegno",
    "Ormai non scatta più foto",
    "Perché crea immagini?",
    "Dove genera le immagini?",
    "Ho creato un'illustrazione ieri",
    "Ieri non volevi mandarmi la foto",
    "Mi mandi un messaggio quando arrivi?",
    "Lei mi manda sempre foto",
    "Gli mandi un selfie ogni sera?",
    "Le fai delle foto bellissime",
    "Fai delle belle foto",
    "Andiamo alla mostra di fotografia",
    "Vorrei sapere dove hai fatto quella foto",
    "Quando mi mandi una foto sono felice",
    "Ti mando una foto io",
    "Voglio bene a te, non alle foto",
    "Mi fai vedere la foto di ieri?",
    "",
    "   ",
]


# ADR 0069: the view rule. The owner asked on 2026-12-17 that "fammi vedere", "voglio vederti" and the like ask for a
# picture; the two write from their phones (ADR 0068), so to show is to send one.
VIEW_POSITIVE = [
    "Fammi vedere!",
    "Fammi vedere come sei vestita",
    "Fammi vedere cosa indossi",
    "Fammi vedere dove sei",
    "Fammi vedere le tue mani",
    "Fammi vedere i tuoi piedi",
    "Fammi vedere il tuo outfit di oggi",
    "Fammi vedere la tua stanza",
    "Fammi vedere il vestito nuovo",
    "Fammi vedere com'è",
    "Dai fammi vedere",
    "Fammi vedere cosa stai facendo",
    "Fammi vedere la tua amica",
    "Fammi vedere il panorama",
    "Fammi vedere te",
    "Voglio vederti",
    "Vorrei vederti adesso",
    "Voglio vederti, dai",
    "Ti voglio vedere",
    "Voglio vederti in pigiama",
    "Vorrei vederti con quel vestito",
    "Fatti vedere",
    "Fatti vedere un po'",
    "Fammiti vedere",
    "Mostrati",
    "Mostrami come sei vestita",
    "Mostrami le tue mani",
    "Mostrami dove sei",
    "Mostrami il tuo gatto",
    "Fammelo vedere",
    "Fammela vedere!",
    "Me lo fai vedere?",
    "Me la fai vedere?",
    "Mi fai vedere come sei vestita?",
    "Mi fai vedere le mani?",
    "Mi fai vedere dove sei?",
    "Mi fai vedere?",
    "Posso vederti?",
    "Fai vedere!",
    "Voglio vedere come sei vestita",
    "Vorrei vedere la tua faccia",
    "Voglio vedere il tuo sorriso",
    "Voglio vedere dove lavori",
    "Fammi dare un'occhiata",
    "Fammi vedere com'è venuto il disegno",
    "Dai fatti vedere!",
    "Fammi vedere come ti sta",
    "Voglio vederti col vestito nuovo",
    "Mostrami la tua cameretta",
    "Fammi vedere che stai facendo",
    "Ti prego fammi vedere",
    "Voglio vedere le tue unghie",
    "Fammi vedere com'è la tua stanza",
    "Vorrei proprio vederti",
    "Fammi vedere un po' di te",
    "Mostrami cosa hai addosso",
    "Fammi vedere il nuovo taglio di capelli",
    "Fammi vedere dove abiti",
    "Voglio vederti adesso, subito",
    "Fammi vedere la vista dalla finestra",
    "Posso vedere il tuo outfit?",
    "Mostrami la tua migliore amica",
    "Voglio vedere quanto sei bella",
    "Fammi vedere le scarpe nuove",
    "Fammi vedere che hai addosso",
    "Su, mostrati",
    "Fammi vedere com'è venuta la torta",
    "Fammi vedere i piedi",
    "Ok fammi vedere allora",
]

# A wish to meet, something of the user's, a thing nobody photographs, or "vedere" in another sense.
VIEW_NEGATIVE = [
    "Voglio vederti stasera",
    "Voglio vederti domani al bar",
    "Non vedo l'ora di vederti",
    "Quando posso vederti?",
    "Vorrei vederti di persona",
    "Posso vederti sabato?",
    "Vorrei vederti più spesso",
    "Voglio vederti presto",
    "Voglio vederti felice",
    "Non voglio vederti triste",
    "Fammi sapere",
    "Fammi pensare",
    "Ci vediamo domani",
    "Voglio vedere un film stasera",
    "Vorrei vedere Roma un giorno",
    "Vorrei vedere il mare con te",
    "Voglio vedere come va a finire",
    "Fammi vedere che mi vuoi bene",
    "Fammi vedere se ho capito",
    "Fatti vedere dal medico",
    "Fatti vedere più spesso",
    "Mostrami la strada",
    "Mostrami la mappa",
    "Mostrami che hai ragione",
    "Vediamo cosa succede",
    "Hai visto il film?",
    "Ti ho vista ieri in centro",
    "Mi fai vedere la foto di ieri?",
    "Domani mi fai vedere la foto?",
    "Voglio vedere cosa succede",
    "Fammi vedere dopo",
    "Non farti vedere così",
    "Lei si fa vedere poco",
    "Quando ti fai vedere?",
    "Voglio vederti appena finisco il turno",
    "Vorrei vederti venerdì sera",
    "Ci possiamo vedere?",
    "Fammi vedere cosa posso fare",
    "Vorrei vedere la partita",
    "Fammi vedere il calendario",
    "Voglio vedere i risultati",
    "Mostrami come si fa",
    "Ti voglio vedere sorridere",
    "Ti voglio vedere contenta",
    "Fammi vedere quanto vali",
    "Voglio vederti alla festa",
    "Vorrei vedere te e le tue amiche al mare domani",
    "Posso vedere di organizzarmi",
    "Fammi vedere se riesco a venire",
    "Fatti vedere ogni tanto",
    "Non mi far vedere certe cose",
    "Voglio vedere con i miei occhi",
    "Vorrei vedere il tuo paese un giorno",
    "Fammi vedere come te la cavi",
    "Voglio vederti vincere",
    "Mi fai vedere la strada per casa tua quando arrivo?",
    "Vorrei vedere la tua città con te",
    "Voglio vederti stare bene",
    "Fammi vedere che sei forte",
]


def test_the_lists_are_large_enough() -> None:
    assert len(POSITIVE) >= 50
    assert len([phrase for phrase in NEGATIVE if phrase.strip()]) >= 50


@pytest.mark.parametrize("message", POSITIVE)
def test_an_imperative_verb_and_an_image_noun_make_a_request(message: str) -> None:
    assert detect_image_request(message, "it") is True


@pytest.mark.parametrize("message", NEGATIVE)
def test_negations_statements_and_missing_nouns_are_not_requests(message: str) -> None:
    assert detect_image_request(message, "it") is False


def test_the_noun_must_come_within_six_words_of_the_verb() -> None:
    assert detect_image_request("mandami a b c d e foto", "it") is True
    assert detect_image_request("mandami a b c d e f foto", "it") is False


def test_the_noun_must_follow_the_verb() -> None:
    assert detect_image_request("Una foto, grazie. Mandami", "it") is False


def test_a_negation_in_another_clause_does_not_cancel_the_request() -> None:
    assert detect_image_request("Non so, mandami una foto", "it") is True


def test_a_language_tag_selects_the_list_by_its_primary_subtag() -> None:
    assert detect_image_request("Mandami una foto", "it-IT") is True
    assert detect_image_request("Mandami una foto", "IT") is True


@pytest.mark.parametrize("language", [None, "", "fr", "xx", "../it"])
def test_a_language_without_lists_never_matches(language: str | None) -> None:
    assert detect_image_request("Mandami una foto", language) is False
    assert detect_image_request("Send me a photo", language) is False


@pytest.mark.parametrize("message", POSITIVE)
def test_one_language_is_read_with_its_own_lists_only(message: str) -> None:
    assert detect_image_request(message, "en") is False


@pytest.mark.parametrize("language", [None, "", "en", "en-US", "fr", "xx", "it"])
def test_any_language_reads_the_message_with_every_list(language: str | None) -> None:
    # The chat's language is the character's; the user may write in another one (ADR 0065).
    assert detect_image_request_any("Voglio una foto di te", language) is True
    assert detect_image_request_any("Send me a photo", language) is True
    assert detect_image_request_any("Lei mi manda sempre foto", language) is False
    assert detect_image_request_any("She sends me photos", language) is False
    assert detect_image_request_any("Envoie-moi une photo", language) is False


@pytest.mark.parametrize("message", VIEW_POSITIVE)
def test_asking_to_see_the_character_or_what_it_can_show_is_a_request(message: str) -> None:
    assert detect_image_request(message, "it") is True


@pytest.mark.parametrize("message", VIEW_NEGATIVE)
def test_a_wish_to_meet_or_to_see_something_else_is_not_a_request(message: str) -> None:
    assert detect_image_request(message, "it") is False


def test_the_view_rule_reads_the_clause_after_the_phrase() -> None:
    # A comma ends the clause: what follows it no longer counts as what is to be seen, nor as a wish to meet.
    assert detect_image_request("Voglio vederti, domani ti racconto", "it") is True
    assert detect_image_request("Fammi vedere, il film dopo", "it") is True
    # A sentence with an image noun follows the first rule: an existing photo is not a new one.
    assert detect_image_request("Fammi vedere la foto di ieri", "it") is True
    assert detect_image_request("Mi fai vedere la foto di ieri?", "it") is False


def test_a_thing_to_see_counts_within_four_words() -> None:
    assert detect_image_request("Fammi vedere a b c mani", "it") is True
    assert detect_image_request("Fammi vedere a b c d mani", "it") is False
