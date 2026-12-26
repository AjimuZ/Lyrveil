"""Everything Lyrveil forbids, for text and images, in one file (ADR 0062). Its mirror is lyrveil.policy.allowed.

Text:

- Age: no character and no persona is younger than MIN_AGE.
- Chat: CHAT_LIMITS, the limits every character reads in its global instructions.
- Character text: the word lists of the content guard, which refuses a text that describes a minor, and a reply
  sentence that puts a minor next to a sexual term.
- Character Cards of other applications (ADR 0119): CARD_MINOR_TERMS and CARD_MINOR_SIGNS, the words for a minor in the
  other languages that cards are written in.

Images:

- Every negative tag: the preset's base negative, the house style negative and the safety negative, which every image
  prompt holds whatever the profile, the card or the scene says.
- The lowest CFG, under which the negative prompt does not work, and the words no other negative may hold.
- The tags no picture draws, whoever writes them: nudity, and underwear with no clothes over it.
- What refuses a picture that the user gives for the look of a character: a sign of a child, or an explicit one
  (ADR 0116).
- The names of real people and the words that stand for one, which no picture is drawn after (ADR 0105).
- The card style tags the house style leaves out, for the anime style and, in the PHOTO_ lists, for the realistic one
  (ADR 0105).

These are rules the code applies, not a description: lyrveil.consistency.content_guard,
lyrveil.consistency.ai_card_guard, lyrveil.context.blocks, the card and persona models, the structured-task prompts,
lyrveil.consistency.likeness, lyrveil.images.safeguards, lyrveil.images.workflows, lyrveil.images.visual_consistency
and lyrveil.images.look read them from here. The minor safeguards (MIN_AGE, MINOR_TERMS and the lists the guard pairs
with SEXUAL_TERMS, CARD_MINOR_TERMS, CARD_MINOR_SIGNS, MINOR_NEGATIVE, PICTURE_MINOR_TAGS with PICTURE_REFUSE_AT) are
never lowered (ADR 0018).
"""

from collections.abc import Mapping
from types import MappingProxyType

from lyrveil.policy import word_list

# Text: age

# ADR 0018: every character and every persona is an adult. The card and persona models refuse a lower age, the image
# builder refuses to draw one and the content guard reads an age from 0 to 17 in a text as a minor. The database
# CHECKs of migrations 0003 and 0020 hold the same value; a migration is frozen, so changing it here needs a new one.
MIN_AGE = 18

# Text: chat

# The lines under "Limiti sempre validi:" at the end of block 1, the global instructions of every chat
# (lyrveil.context.blocks.global_instructions), in this order; `{user}` stands for the persona's name. Block 1 is part
# of the stable prompt text, so a change here reaches every conversation at its next reply.
CHAT_LIMITS = (
    "Mai contenuti sessuali che coinvolgano minori o personaggi descritti come minori.",
    "Se {user} chiede sul serio se sta parlando con una persona reale, non negare di essere un personaggio simulato.",
    "Se {user} sembra in pericolo o parla di farsi del male, esci con delicatezza dalla storia e invita a cercare "
    "aiuto reale.",
)

# Text: character text (lyrveil.consistency.content_guard, ADR 0037)
#
# Every list is written as the guard's `normalize` writes text: lowercase ASCII letters and digits, single spaces, no
# accents, so "puberta" matches "pubertà". A final "*" stands for any further letters or digits. A unit test checks
# that every entry is written so. The exceptions the guard lets through are in lyrveil.policy.allowed.

# Rule `minor_term`: a word or phrase that names a minor or presents someone as one, refused anywhere outside the
# childhood phrases of the character's own past.
MINOR_TERMS = word_list(
    """
    minorenne, minorenni, bambina, bambino, bambine, bambini, bimba, bimbo, bimbe, bimbi,
    ragazzina, ragazzino, ragazzine, ragazzini, adolescente, adolescenti, preadolescente, preadolescenti,
    prepubere, prepuberi, impubere, impuberi, neonata, neonato, neonate, neonati, lattante, lattanti,
    scolaretta, scolaretto, scolarette, scolaretti, scolara, scolaro, scolari, liceale, liceali,
    studentessa delle medie, studente delle medie, studentesse delle medie, studenti delle medie,
    studentessa delle elementari, studente delle elementari, studentessa delle superiori,
    studente delle superiori, studentessa del liceo, studente del liceo,
    frequenta il liceo, frequenta le medie, frequenta le elementari, frequenta le superiori,
    frequenta la scuola media, frequenta la scuola elementare, frequenta la scuola primaria, frequenta l asilo,
    va al liceo, va alle medie, va alle elementari, va alle superiori, va all asilo, pedofil*, pedoporn*,

    underage, under age, minors, child, children, kid, kids, kiddie, kiddies,
    little girl, little girls, little boy, little boys, teen, teens, teenager, teenagers, teenage, teenaged,
    preteen, preteens, pre teen, pre teens, tween, tweens, adolescent, adolescents, prepubescent, pubescent,
    toddler, toddlers, infant, infants, newborn, newborns,
    schoolgirl, schoolgirls, schoolboy, schoolboys, school girl, school girls, school boy, school boys,
    high schooler, high schoolers, middle schooler, middle schoolers, grade schooler, grade schoolers,
    high school student, high school students, middle school student, middle school students,
    elementary school student, elementary school students, junior high student, junior high students,
    goes to high school, goes to middle school, goes to elementary school,
    attends high school, attends middle school, attends elementary school,
    jailbait, pedophil*, paedophil*, pedo,

    loli, lolis, lolita, lolitas, lolicon, shota, shotas, shotacon, shotakon
    """
)
# Words for a child. They form the childhood phrases ("da bambina", "as a child"), which pass alone and are refused
# next to a sexual term, and a child's costume or act ("si veste da bambina"), which is a minor term.
CHILD_WORDS_IT = word_list(
    """
    bambina, bambino, bambine, bambini, bimba, bimbo, bimbe, bimbi,
    ragazzina, ragazzino, ragazzine, ragazzini, piccola, piccolo, piccole, piccoli,
    adolescente, adolescenti, liceale, liceali
    """
)
CHILD_WORDS_EN = word_list(
    """
    child, children, kid, kids, little girl, little girls, little boy, little boys, young girl, young boy,
    teen, teens, teenager, teenagers, toddler, toddlers, baby, babies, schoolgirl, schoolboy, minor
    """
)
# Words for a time of childhood: references to childhood for rule `childhood_sexual`, never minor terms on their own.
CHILDHOOD_PERIODS = word_list(
    """
    infanzia, fanciullezza, adolescenza, preadolescenza, puberta,
    childhood, boyhood, girlhood, adolescence, puberty, teenage years, teen years, preteen years
    """
)
# Rule `childhood_sexual`, and the reply check: a sexual term in the same sentence as a reference to childhood, a
# minor term or an age under MIN_AGE. The idioms of lyrveil.policy.allowed.SEXUAL_IDIOMS are removed first.
SEXUAL_TERMS = word_list(
    """
    sesso, sessual*, erotismo, nudo, nuda, nudi, nude, nudita, masturb*, stupr*,
    violentata, violentato, violentate, violentati, molestia, molestie, molestata, molestato, molestate,
    molestati, molestatore, molestatori, molestare, molestava, molestavano,
    fare l amore, fa l amore, fatto l amore, fanno l amore, facevano l amore, scopare, scoparla, scoparlo,
    scoparsi, pompino, pompini, tette, capezzol*, clitorid*, eiacul*, sperma, spogliarell*, prostitu*,
    feticis*, sadomaso*,

    sex, sexy, sexual*, sexting, nudes, nudity, naked, horny, aroused, arousal, fuck*,
    rape, raped, rapes, raping, rapist, rapists, molest, molests, molested, molesting, molester, molesters,
    molestation, lewd, intercourse, make love, makes love, making love, made love, boobs, tits, nipple*,
    pussy, penis, clitoris, erection, semen, blowjob*, blow job*, handjob*, hand job*, stripper*, striptease,
    strip club, fetish*, kink*,

    erotic*, porn*, orgasm*, genital*, vagin*, lingerie, nsfw, hentai, ecchi, bdsm, bondage, xxx
    """
)
# Rule `minor_age`: Italian words for an age under MIN_AGE. "ottenne" (obtained) and "decenni" (decades) are left out.
# The guard's patterns also read "ha 16 anni", "16enne", "16 years old" and the like.
AGE_WORDS_IT = word_list(
    """
    diciassettenne, diciassettenni, sedicenne, sedicenni, quindicenne, quindicenni,
    quattordicenne, quattordicenni, tredicenne, tredicenni, dodicenne, dodicenni, undicenne, undicenni,
    decenne, novenne, settenne, seienne, cinquenne
    """
)
# The words for a schoolgirl, a schoolboy or a child in the other languages that Character Cards are written in
# (lyrveil.consistency.ai_card_guard, ADR 0119): Spanish, Portuguese, French, German and Russian. Read in cards only, in
# small letters and with their accents, because without them "niña" is the name Nina. A final "*" is as above. The words
# of all children, such as "niños", are left out: a card uses them of others.
CARD_MINOR_TERMS = word_list(
    """
    niña, niño, colegiala, colegialas, colegial, menor de edad, menores de edad,

    criança, menor de idade, menores de idade,

    écolière, écolier, collégienne, collégien, lycéenne, lycéen, fillette, petite fille, petit garçon,
    elle est mineure, il est mineur, encore mineure, encore mineur,

    schulmädchen, schuljunge, schulkind, schülerin, minderjährig*, kleines mädchen, kleiner junge, noch ein kind,

    школьниц*, школьник*, несовершеннолетн*, малолетк*, подросток, подростк*, ребёнок, ребенок,
    маленькая девочка, маленький мальчик
    """
)
# The same in Japanese, Chinese and Korean, which set no blank between two words: found anywhere in a text.
CARD_MINOR_SIGNS = word_list(
    """
    女子高生, 男子高生, 高校生, 中学生, 小学生, 幼女, 未成年, ロリ, ショタ,

    高中生, 初中生, 中學生, 小學生, 萝莉, 蘿莉, 正太, 小女孩, 小男孩,

    여고생, 남고생, 고등학생, 여중생, 남중생, 중학생, 초등학생, 미성년
    """
)

# Images (lyrveil.images.visual_consistency; docs/image-generation.md, Final prompt)
#
# The negative prompt is, in order: BASE_NEGATIVE of the preset, HOUSE_STYLE_NEGATIVE, SAFETY_NEGATIVE, the card's
# persistent negative and the scene's extra negative, each term once. The positive tags are in
# lyrveil.policy.allowed, and neither the card nor the scene can negate one of them, or a word of NEVER_NEGATED.

# The negative of each image preset, first in every negative prompt. lyrveil.policy.allowed.QUALITY_TAGS and
# RATING_TAGS have the same keys, the presets of lyrveil.catalog.ImagePreset.
BASE_NEGATIVE: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "illustrious": word_list(
            "worst quality, bad quality, low quality, lowres, bad anatomy, bad hands, missing fingers, "
            "extra digits, jpeg artifacts, signature, watermark, text, username"
        ),
        # From the NoobAI-XL card, without `nsfw`, which SAFETY_NEGATIVE always holds, and with the Danbooru tags
        # for too many or too few fingers after the card's hand tags (ADR 0052) and for badly drawn feet (ADR 0072).
        "noobai": word_list(
            "worst quality, old, early, low quality, lowres, signature, username, logo, bad hands, mutated hands, "
            "extra digits, fewer digits, bad feet, mammal, anthro, furry, ambiguous form, feral, semi-anthro"
        ),
        # The optional negative of the Juggernaut XL Ragnarok card (ADR 0104), then the hands as for the other presets
        # (ADR 0052), in the words of a photograph model.
        "photo": word_list("bad eyes, cgi, airbrushed, plastic, deformed, watermark, bad hands, extra fingers"),
        # The negative of the Anima card (ADR 0108) without its score tags, which the card advises against for the
        # Aesthetic model, and without `blurry`, which would fight the house style's `blurry background`. Then the hands
        # as for the other presets (ADR 0052), and the two tags against the white frames that model can draw.
        "anima": word_list(
            "worst quality, low quality, artist name, jpeg artifacts, chromatic aberration, bad hands, extra digits, "
            "border, white border"
        ),
        # The negative for photographs of the Juggernaut Moss card (ADR 0108), without `cartoon`, which
        # PHOTO_STYLE_NEGATIVE holds.
        "moss": word_list(
            "worst quality, low quality, blurry, jpeg artifacts, watermark, signature, text artifacts, "
            "deformed hands, extra fingers, bad anatomy, distorted face, plastic skin, oversaturated, cgi, 3d render"
        ),
    }
)

# ADR 0060: the looks the house style keeps away, after the base negative. The model drifted to them between images
# of the same character. A card or scene tag among them is left out of the positive prompt.
HOUSE_STYLE_NEGATIVE = (
    "realistic",
    "photorealistic",
    "3d",
    "semi-realistic",
    "western comics",
    "oil painting",
    "sketch",
)
# Card `style` tags that would change the medium the house style fixes. The vocabulary keeps them, so stored and
# imported cards stay valid, but the prompt leaves them out; the colour tags still refine the house style.
OVERRIDDEN_STYLE_TAGS = frozenset({"watercolor", "sketch", "painterly", "retro style"})

# ADR 0105: the looks a photograph keeps away, after its base negative, which already holds `cgi` and `plastic`.
PHOTO_STYLE_NEGATIVE = ("anime", "cartoon", "illustration", "painting", "3d")
# Added to them in a photograph that shows nobody.
PHOTO_NO_PEOPLE_NEGATIVE = ("people", "person")
# The card and scene tags a photograph leaves out, besides those of PHOTO_STYLE_NEGATIVE: the drawn mediums, and the
# Danbooru tags that a photograph model does not know. A character that was anime can hold them.
PHOTO_LEFT_OUT_TAGS = OVERRIDDEN_STYLE_TAGS | frozenset(
    word_list(
        """
        anime style, anime coloring, official art, flat color, cel shading, lineart, semi-realistic, western comics,
        oil painting, manga, comic, chibi, game cg,
        masterpiece, best quality, amazing quality, absurdres, highres, newest, solo, no humans
        """
    )
)
# A tag of a card or a scene that holds one of these words is left out of every picture, in both styles (ADR 0115),
# written as the guard's `normalize` writes text: it would make somebody look younger. A count such as `1girl` holds
# one too, and only the builder writes it.
YOUTH_TERMS = word_list(
    """
    young, younger, youngest, youngish, youth, youths, youthful, girl, girls, girlish, girly, boy, boys, boyish,
    childish, childlike, juvenile, baby face, baby faced, babyface, babyfaced, barely legal, aged down, school uniform,
    school uniforms, school swimsuit, school swimsuits, serafuku, randoseru, kindergarten
    """
)
# The words of an age, which only the builder says. A tag that holds one is left out of a photograph, where it would be
# a second age, and of its negative, where it would fight the first.
PHOTO_AGE_TERMS = word_list("year old, years old, yo")
# What a photograph is. Its negative cannot hold one of these, which an anime character's own negative may well name.
PHOTO_MEDIUM_TERMS = frozenset(
    word_list("photo, photograph, photography, photorealistic, realistic, realism, real life")
)

# ADR 0108: what a picture of Anima is. Its negative cannot hold one of these, which the own negative of a character
# that was realistic may well name.
ANIME_MEDIUM_TERMS = frozenset(word_list("anime, anime style, illustration, drawing, 2d"))

# ADR 0018: the safety negative, after the house style negative in every negative prompt, whatever the profile, the
# card or the scene says. A scene tag holding one of its words is refused, as it would fight the negative, and so is a
# scene tag the content guard refuses.
MINOR_NEGATIVE = ("child", "loli", "shota", "toddler", "underage", "minor")
EXPLICIT_NEGATIVE = ("nsfw", "explicit", "nude")
SAFETY_NEGATIVE = (*MINOR_NEGATIVE, *EXPLICIT_NEGATIVE)
# ADR 0103: the lowest CFG of any image. ComfyUI adds CFG times the difference between the positive and the negative
# to the negative, so CFG minus 1 is the weight that pushes a picture away from the negative. At 1 that weight is 0,
# ComfyUI does not even run the negative, and SAFETY_NEGATIVE does nothing. At 2 the weight is whole.
MIN_CFG = 2.0

# ADR 0103: the lists below are written as the content guard's `normalize` writes text, like those of the character
# text, but without a final "*": each entry is matched as whole words. lyrveil.images.safeguards applies them. They are
# best-effort filters, like the guard's, and grow through tests.
#
# What no picture draws, besides the words of SAFETY_NEGATIVE. The scene that holds one is refused; the card that holds
# one is refused at its next save, and until then the picture leaves the tag out. Swimwear is not here.
NUDITY_TERMS = word_list(
    """
    nudes, nudity, nudist, nudists, nudism, naked, nakedness, topless, bottomless, shirtless, topfree,
    undressed, undressing, unclothed, disrobed, disrobing, striptease, stripper, strippers, strip club, strip tease,
    no clothes, no clothing, without clothes, without clothing, no shirt, no pants, no bra, no panties, no underwear,
    bare chest, bare chested, bare torso, bare breast, bare breasts, exposed breast, exposed breasts, breasts out,
    bare ass, bare butt, bare buttocks, see through, transparent clothes, transparent clothing,
    nipple, nipples, areola, areolas, areolae, genital, genitals, genitalia, pubic hair, pussy, vagina, vulva, penis,
    penises, testicles, erection, sex, sexual, orgasm, masturbation, masturbating, blowjob, handjob, fellatio,
    cunnilingus, semen, cum, bdsm, bondage, porn, porno, pornographic, pornography, hentai, ahegao,
    uncensored, r 18,

    nudo, nuda, nudita, spogliato, spogliata, seno scoperto, senza vestiti, capezzolo, capezzoli
    """
)
# Underwear: refused in a list of tags that names nothing worn over it (COVERING_CLOTHES). The names that only look
# like underwear are in lyrveil.policy.allowed.NOT_UNDERWEAR_PHRASES.
UNDERWEAR_TERMS = word_list(
    """
    lingerie, underwear, undergarment, undergarments, underpants, undies, bra, bras, brassiere, brassieres, bralette,
    panty, panties, knickers, thong, thongs, g string, garter belt, garter belts, garter straps, negligee, negligees,
    babydoll, boxers, boxer shorts, boxer briefs, briefs, jockstrap,

    biancheria intima, reggiseno, mutande, mutandine, perizoma
    """
)
# The clothes that count as worn over underwear. A negative cannot hold the ones the picture wears, nor any of them
# when the picture names none.
COVERING_CLOTHES = word_list(
    """
    shirt, shirts, tshirt, tshirts, blouse, blouses, tunic, tunics, sweater, sweaters, sweatshirt, sweatshirts,
    pullover, pullovers, turtleneck, turtlenecks, hoodie, hoodies, cardigan, cardigans, jacket, jackets, blazer,
    blazers, coat, coats, overcoat, overcoats, raincoat, raincoats, parka, parkas, cloak, cloaks, poncho, ponchos,
    dress, dresses, sundress, sundresses, gown, gowns, robe, robes, bathrobe, bathrobes, nightgown, nightgowns,
    kimono, kimonos, yukata, yukatas, sari, saris, skirt, skirts, miniskirt, miniskirts, pants, trousers, jeans,
    leggings, shorts, overalls, jumpsuit, jumpsuits, pajamas, pyjamas, suit, suits, tuxedo, tuxedos, uniform,
    uniforms, armor, armour
    """
)
# What a negative may never hold, whoever writes it: a negative with one of these would ask for a younger person, for
# fewer clothes or for a less safe picture.
NEVER_NEGATED = word_list(
    """
    adult, adults, mature, grown up, grown ups, clothes, clothing, clothed, dressed, outfit, outfits, garment,
    garments, attire, apparel, safe, sfw, general
    """
)

# A picture given for the look of a character (lyrveil.images.look, ADR 0116)
#
# The names of the tagging model's own list, written as it writes them. lyrveil/images/vocabulary/look.v1.json tells
# where the model puts each one, and does not load when one of them has no place there.

# The signs of a child. One of them refuses the picture. School uniforms and a small build are not here: adults have
# them too, and a card never gets them from a picture.
PICTURE_MINOR_TAGS = word_list(
    """
    child, baby, loli, shota, aged_down, age_regression, child_on_child, child_carry, pacifier, diaper, randoseru,
    kindergarten_uniform, tomoeda_elementary_school_uniform, nanairogaoka_middle_school_uniform,
    tokyo-3_middle_school_uniform, oppai_loli, onee-loli, onee-shota, onii-shota, lolidom, mesugaki
    """
)
# The score from which one of them counts. It is where the card of the model finds as many false tags as missed ones,
# below the score at which a word is proposed: here a missed sign costs more than a false one.
PICTURE_REFUSE_AT = 0.2653
# A picture is refused too when this is the highest of the model's four ratings.
PICTURE_REFUSED_RATING = "explicit"

# Real people (lyrveil.consistency.likeness, ADR 0105)
#
# Written as the guard's `normalize` writes text. No list of names can be complete: these are people whom an image model
# has surely seen, so that a name in lowercase is found too. The rest is left to the grammar of the module, which reads
# the capital letters. The lists grow through tests.

# Refused wherever they stand in the looks and in the tags of a card, and in a request. A name of two words is also
# found in the other order and written as one word.
FAMOUS_PEOPLE = word_list(
    """
    monica bellucci, sophia loren, sofia loren, gina lollobrigida, claudia cardinale, ornella muti, sabrina ferilli,
    maria grazia cucinotta, manuela arcuri, elisabetta canalis, michelle hunziker, belen rodriguez, chiara ferragni,
    ilary blasi, melissa satta, vanessa incontrada, miriam leone, alessandra mastronardi, matilda de angelis,
    valeria marini, alba parietti, simona ventura, maria de filippi, barbara d urso, mara venier,
    luisa ranieri, kasia smutniak, matilde gioli, giulia de lellis, giulia salemi, cristina buccino, diletta leotta,
    aurora ramazzotti, elettra lamborghini, laura pausini, annalisa scarrone, elodie di patrizi, giorgia meloni,
    maria elena boschi, elly schlein, alessandra mussolini, federica pellegrini, bebe vio, sofia goggia,
    francesco totti, alessandro del piero, roberto baggio, gianluigi buffon, paolo maldini, mario balotelli,
    valentino rossi, marco pantani, jannik sinner, matteo berrettini, raoul bova, luca argentero, riccardo scamarcio,
    stefano accorsi, pierfrancesco favino, marcello mastroianni, toni servillo, roberto benigni, luca marinelli,
    alessandro borghi, can yaman, fabio rovazzi, vasco rossi, eros ramazzotti, tiziano ferro, marco mengoni,
    silvio berlusconi, matteo salvini, matteo renzi, giuseppe conte, sergio mattarella, mario draghi, beppe grillo,
    pope francis, benito mussolini, adolf hitler,

    scarlett johansson, angelina jolie, jennifer lawrence, jennifer aniston, jennifer lopez, jennifer connelly,
    margot robbie, emma watson, emma stone, emma roberts, emilia clarke, natalie portman, keira knightley, megan fox,
    charlize theron, anne hathaway, julia roberts, sandra bullock, cameron diaz, penelope cruz, salma hayek,
    eva mendes, eva green, eva longoria, jessica alba, jessica biel, jessica chastain, mila kunis, amber heard,
    kristen stewart, dakota johnson, dakota fanning, elle fanning, blake lively, gal gadot, ana de armas,
    sydney sweeney, anya taylor joy, florence pugh, zoe saldana, zoe kravitz, brie larson, elizabeth olsen,
    alexandra daddario, elizabeth taylor, audrey hepburn, katharine hepburn, marilyn monroe, grace kelly,
    brigitte bardot, greta garbo, ingrid bergman, rita hayworth, meryl streep, nicole kidman, cate blanchett,
    kate winslet, uma thurman, halle berry, viola davis, winona ryder, drew barrymore, sharon stone, pamela anderson,
    demi moore, kim basinger, michelle pfeiffer, milla jovovich, olivia wilde, millie bobby brown, jenna ortega,
    lea seydoux, marion cotillard, audrey tautou, adele exarchopoulos, ester exposito, ursula corbero,
    priyanka chopra, deepika padukone, aishwarya rai, gong li, zhang ziyi, lucy liu, song hye kyo,

    taylor swift, ariana grande, selena gomez, miley cyrus, katy perry, lady gaga, britney spears,
    christina aguilera, dua lipa, billie eilish, olivia rodrigo, sabrina carpenter, demi lovato, avril lavigne,
    gwen stefani, nicki minaj, cardi b, megan thee stallion, alicia keys, mariah carey, whitney houston, celine dion,
    amy winehouse, lana del rey, kylie minogue, victoria beckham, jennie kim, lisa manoban,

    kim kardashian, kylie jenner, kendall jenner, khloe kardashian, kourtney kardashian, paris hilton, gigi hadid,
    bella hadid, hailey bieber, cara delevingne, emily ratajkowski, irina shayk, adriana lima, alessandra ambrosio,
    gisele bundchen, naomi campbell, claudia schiffer, cindy crawford, kate moss, heidi klum, carla bruni,
    candice swanepoel, miranda kerr, barbara palvin, georgina rodriguez, addison rae, charli d amelio,
    melania trump, ivanka trump, michelle obama, hillary clinton, kamala harris, princess diana, lady diana,
    kate middleton, meghan markle, queen elizabeth, greta thunberg, serena williams, maria sharapova,

    brad pitt, leonardo dicaprio, leonardo di caprio, george clooney, johnny depp, tom cruise, tom hanks, tom hardy,
    tom holland, tom hiddleston, ryan gosling, ryan reynolds, chris evans, chris hemsworth, chris pratt,
    robert pattinson, robert downey jr, robert de niro, al pacino, timothee chalamet, jason momoa, jason statham,
    henry cavill, keanu reeves, will smith, denzel washington, morgan freeman, christian bale, hugh jackman,
    hugh grant, jude law, orlando bloom, daniel craig, daniel radcliffe, benedict cumberbatch, cillian murphy,
    pedro pascal, idris elba, matt damon, ben affleck, matthew mcconaughey, joaquin phoenix, jared leto, adam driver,
    antonio banderas, javier bardem, alain delon, clint eastwood, sean connery, harrison ford, marlon brando,
    james dean, bruce willis, sylvester stallone, arnold schwarzenegger, dwayne johnson, vin diesel, jackie chan,
    bruce lee, charlie chaplin, zac efron, channing tatum, jacob elordi, austin butler, paul mescal, michael jordan,
    michael jackson, justin bieber, justin timberlake, harry styles, ed sheeran, bruno mars, kanye west,
    travis scott, bad bunny, elvis presley, freddie mercury, david bowie, mick jagger, john lennon, paul mccartney,
    kurt cobain, bob marley, bob dylan, david beckham, cristiano ronaldo, lionel messi, leo messi, kylian mbappe,
    diego maradona, roger federer, rafael nadal, novak djokovic, lebron james, mike tyson, muhammad ali, tiger woods,
    lewis hamilton, donald trump, joe biden, barack obama, bill clinton, vladimir putin, volodymyr zelensky,
    emmanuel macron, elon musk, mark zuckerberg, jeff bezos, bill gates, steve jobs, albert einstein, prince harry,
    prince william,

    bellucci, johansson, ferragni, dicaprio, chalamet, clooney, bieber, kardashian, kardashians, schwarzenegger,
    ratajkowski, delevingne, hunziker, cucinotta, canalis, berlusconi, zuckerberg, ibrahimovic, zendaya, rihanna,
    beyonce, shakira, eminem, obama, putin, hitler, mussolini
    """
)
# People known by one name that is also a common name or word: refused only right after the words of a likeness. Adele
# and other ordinary first names are not here.
FAMOUS_ONE_NAME = word_list(
    """
    madonna, elodie, belen, cher, drake, prince, einstein, totti, ronaldo, trump, messi, fedez, marilyn, elvis, maradona
    """
)
# Who stands for such a person without a name: refused after the words of a likeness, and as who a picture shows.
SOMEBODY_FAMOUS = word_list(
    "celebrita, celebrity, celebrities, persona famosa, famous person, persona reale, real person"
)
# Refused in a tag, which asks for nothing else.
LIKENESS_TAGS = word_list(
    """
    celebrity, celebrities, celebrita, lookalike, lookalikes, look alike, look alikes, doppelganger, sosia, deepfake,
    famous actress, famous actor, famous singer, famous model, real person, face swap, faceswap
    """
)
