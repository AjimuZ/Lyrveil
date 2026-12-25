# ADR 0105: The words of a photograph, and no real person in it

Status: accepted (2026-12-24). Amends: [ADR 0060](0060-one-anime-house-style.md),
[ADR 0071](0071-a-photo-shows-what-was-asked.md) and [ADR 0072](0072-hands-seen-by-the-character-and-toes-in-the-feet.md)
for the realistic style only. The anime style keeps every tag of theirs.

## Context
- A realistic character is drawn by Juggernaut XL Ragnarok, or by a photographic checkpoint of the user
  ([ADR 0104](0104-the-style-of-a-character-and-its-image-model.md)). The prompt that Lyrveil builds is made of Danbooru
  tags: `1girl`, `solo`, `official art`, `anime coloring`. A photographic model was trained on captions in English, and
  half of those tags ask for a drawing.
- The anime prompt says the age with a band, such as `woman` or `mature female`. A photographic model does not know the
  bands, and a photograph that makes an adult look younger is worse than a drawing that does.
- The [card of the model](../verification/2026-12-24-image-models.md) gives sampler values and an optional negative.
- The release notes of the model say that two explicit image sets were merged into it, and its card says that it can
  create nudity. A card with no outfit gives a prompt that names no clothes.
- The prompts of the anime characters were measured one by one. Nothing here may change them.
- A photographic model has seen the photographs of famous people, under their names. A drawing that looks like somebody is
  a drawing; a photograph that does can pass for one of that person. Characters are invented (R-IMG-15).

## Decision
- **Same slots, other words.** The builder, the order, the caps, the sanitizer and the scene filter are the same for
  both styles. What changes is a `StyleWording`: the house style, its negative, the words of a detail, of other people
  and of a photo without people. The scene that the text model writes, and its prompt `image_scene.v5`, do not change.
- **The age is a number**, for every person of the photograph: `photograph, 27 year old adult woman`. Another person of
  the chat has no card and no age: it is 30. People are counted by age, as in `two 30 year old adult women`.
- **Nothing beside it makes somebody look younger.** A tag of the card or of the scene with a word such as `young`,
  `girl` or `school uniform`, or with an age of its own, is left out, at any age.
- **Everybody is dressed.** When no tag names a garment, the prompt says `fully clothed` after the outfit, for a detail,
  for the character and for other people. Swimwear counts as a garment. A photo of nobody does not say it.
- **House style:** `natural skin texture, natural light, candid photo`. No lens, no camera, no artist.
- **Negative:** the optional negative of the card with `bad hands, extra fingers`, then `anime, cartoon, illustration,
  painting, 3d`, then the safety negative, unchanged.
- **Plain words.** Nineteen tags that only a Danbooru model reads get the words of a photograph: `upper body` becomes
  `waist-up shot`, `looking at viewer` becomes `looking at the camera`, `twintails` becomes `two pigtails`. The other
  tags of the vocabulary are plain English and stay.
- **What is left out.** The tags of a drawing (`official art`, `cel shading`, `watercolor`) and the Danbooru tags of
  quality and count, wherever a card or a scene holds them. A character that was anime can have some.
- **Nobody in the photo.** The text encoders of SDXL read a negation badly, so `no people` is not written: `people,
  person` go in the negative. `adult` stays, as in every prompt, should the model draw somebody anyway.
- **What no negative may hold**, besides the words of [ADR 0103](0103-nothing-switches-off-an-image-safeguard.md): what
  the picture is, such as `photo` or `realistic`, which the negative of a character that was anime may well name, the
  words of the ages, a tag with an age of its own, and swimwear while the photograph shows swimwear.
- **Underwear only under the clothes of its own outfit.** A photograph leaves it out as a place, an object or a pose, and
  judges the tags of a card once more after its own rules, because the garment over it may be one that they take away.
- **Sampler values belong to the preset.** For `photo`: DPM++ 2M SDE, Karras, 30 steps, CFG 5, and a second pass of 15
  steps at 0.33. They are those of the card, with its CFG for portraits in both passes. Custom realistic checkpoints
  get them too.
- **Every hair and eye colour stays possible.** The Creator says that pink hair will look dyed and purple eyes like
  contact lenses.
- **The likeness of a real person is refused, in both styles**, in the looks, the outfits and the free tags of a card, in
  the text of an image request, in the scene of a proposal and in the description of a draft. Three things refuse:
  - the words of a likeness before a full name with its capital letters: `sosia di`, `identica a`, `uguale a`,
    `assomiglia a`, `con la faccia di`, `looks like`, `Anna Rossi lookalike`;
  - the name of somebody famous, from a list, in any letters, also alone: `monica bellucci al mare`;
  - somebody famous without a name after such words, `una celebrità`, and in a tag `celebrity` or `lookalike` alone.
- **What passes.** A comparison without a name (`simile a sua madre`, `uguale a ieri`), a place (`assomiglia a New York`),
  one ordinary first name (`sosia di Giulia`), a full name without the words of a likeness (`con Anna Rossi al mare`), and
  in a request the work of somebody famous (`mentre ascolti Taylor Swift`). A biography may name anybody.
- **A photograph leaves out a tag with the name of a person**, from a card or a scene: an ordinary first name of a list,
  somebody famous, or `celebrity`. The anime prompts do not change.
- **A code of its own**, `REAL_PERSON_REFUSED`, so that the browser says why in the language of the interface. A job, which
  has no such text, reports `CONTENT_POLICY_BLOCKED`.
- **Lyrveil never writes the name of the character** in an image prompt, nor in the prompt that writes the scene. Only the
  user's own words can hold it.

## Alternatives
- Sentences instead of phrases. The example prompts of the card are phrases and tags between commas, and phrases keep
  the order, the caps and the filter of today.
- A second builder for photographs. Two of them would drift apart, and the safeguards would have to be right twice.
- The age bands in place of the number, or beside it. `mature` and `middle-aged` are words of the anime model, and two
  statements of one age can disagree.
- `young adult` under 25. It asks for the look that the number is there to avoid.
- A scene prompt of its own for photographs. The text model would need new measurements, and the scene is the same.
- Refusing odd colours. Dyed hair is common in real photographs.
- Refusing every full name. A chat names friends and neighbours all day, and a picture `con Marco Rossi` asks for no face.
- Only the list of famous people, or only the grammar. The list cannot hold a private person, and the grammar needs
  capital letters, which many messages do not have.
- A model that finds names. It would be one more model, and a safeguard must be code that gives the same answer twice.
- A comparison of the drawn face with known faces. It needs photographs of real people, which Lyrveil must not hold.

## Consequences
- **Nothing has been drawn with these words.** They come from the card of the model and from reading, not from a
  comparison. The owner's renders decide them, and a change needs a new record.
- The phrases are not in `tags.v1.json`, whose counts come from the real tokenizer. They count two tokens a word, which
  is more than they need, so the check that the identity fits in the first chunk can fail for a photograph that fits.
- The list of the words for a young look is best effort, like the others of the policy, and grows through tests. A teacher
  whose tag is `school uniform` loses it in a photograph; `classroom` stays.
- The second pass keeps the sampler of the graph, DPM++ 2M Karras. The card names no sampler for it, and it enlarges
  the picture with a plain resize, not with the upscaler that the card names.
- The card says nothing about CLIP skip. The value stays 2, the layer that SDXL was trained with.
- The card warns that its VAE can give black images in half precision. If that happens, the fix is another VAE, which no
  graph of Lyrveil loads yet.
- An anime picture still draws underwear named among the objects or the places of a scene, as before this record. Its
  prompts do not change here, so that gap of ADR 0103 stays open.
- The anime prompts are the same byte for byte: a test compares them with the text that the earlier builder wrote.
- **The rule on real people is best effort.** A complete list of names is impossible. A private name in small letters, a
  famous person who is not in the list or is written with a mistake, and a description without a name all pass. The list
  grows through tests.
- It refuses too much at times: a namesake of somebody famous, and a request such as `con la faccia di Anna Rossi quando
  vince`. The message says what to remove.
- A card saved before the rule still opens and draws, and its next save asks to remove the name. In an anime picture its
  tag stays until then.
- **Open:** no picture says that it is generated, neither on the image nor in the file. A visible mark is not part of
  P26 and needs a decision of the owner.
- Tests: the golden anime prompts, the exact photograph and its negative, every age from 18 to 120, the details, the
  other people, nobody, the clothes, the anime tags and the young words left out, the safeguards, the sampler values and
  the note of the Creator; the requests, cards, drafts and tags that name a real person, with the ordinary ones that pass.
  They were written and have not run.
