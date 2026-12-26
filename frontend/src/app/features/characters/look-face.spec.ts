// T-CHR-25, the text about a face when a picture tells of its skin, freckles or beard: what goes and what stays. Every
// row holds the kinds that the picture tells, the text of the form and what is left of it before the new phrase.
import { FaceKind, withFacePhrase } from './look-face';

const ALL: readonly FaceKind[] = ['skin', 'freckles', 'beard'];
const SKIN: readonly FaceKind[] = ['skin'];
const FRECKLES: readonly FaceKind[] = ['freckles'];
const BEARD: readonly FaceKind[] = ['beard'];

type Row = readonly [kinds: readonly FaceKind[], present: string, left: string];

function check(rows: readonly Row[], phrase: string): void {
  for (const [kinds, present, left] of rows) {
    const label = `${kinds.join(', ')}: ${present}`;
    expect(withFacePhrase(present, phrase, kinds), label).toBe(left === '' ? phrase : `${left} ${phrase}`);
  }
}

describe('withFacePhrase (T-CHR-25)', () => {
  it('keeps the Italian words that a picture does not tell', () => {
    check(
      [
        [ALL, '', ''],
        [ALL, 'Viso ovale', 'Viso ovale.'],
        [ALL, 'Viso ovale con lentiggini.', 'Viso ovale.'],
        [ALL, 'Viso ovale, pelle scura, naso dritto.', 'Viso ovale, naso dritto.'],
        [ALL, 'Pelle olivastra e zigomi alti.', 'Zigomi alti.'],
        [ALL, 'Carnagione chiara.', ''],
        [ALL, 'viso ovale, pelle scura', 'Viso ovale.'],
        [SKIN, 'Viso ovale.\nPelle scura.\nOcchi grandi.', 'Viso ovale.\nOcchi grandi.'],
        [SKIN, 'Ha la pelle scura e gli occhi grandi.', 'Gli occhi grandi.'],
        [SKIN, 'Viso ovale dalla pelle chiara e liscia.', 'Viso ovale.'],
        [SKIN, "Viso ovale dall'incarnato chiaro.", 'Viso ovale.'],
        [SKIN, 'Viso duro ma con pelle delicata.', 'Viso duro.'],
        // A noun alone says nothing.
        [SKIN, 'Volto dalla carnagione olivastra.', ''],
      ],
      'Pelle chiara.',
    );
  });

  it('keeps the English words that a picture does not tell', () => {
    check(
      [
        [ALL, 'Oval face with freckles across the nose.', 'Oval face.'],
        [ALL, 'Olive skin and high cheekbones.', 'High cheekbones.'],
        [ALL, 'Strong jaw, a short beard.', 'Strong jaw.'],
        [ALL, 'Pale complexion; full lips.', 'Full lips.'],
        [FRECKLES, 'Freckles, a small nose and full lips.', 'A small nose and full lips.'],
        [BEARD, 'Clean-shaven, with a square jaw.', 'A square jaw.'],
        [BEARD, 'Oval face, no beard, thin lips.', 'Oval face, thin lips.'],
      ],
      'Fair skin.',
    );
  });

  it('leaves the kinds that the picture does not tell', () => {
    check(
      [
        [BEARD, 'Viso squadrato, pelle scura.', 'Viso squadrato, pelle scura.'],
        [SKIN, 'Viso rotondo, pelle chiara con lentiggini.', 'Viso rotondo con lentiggini.'],
        [FRECKLES, 'Viso rotondo, pelle chiara con lentiggini.', 'Viso rotondo, pelle chiara.'],
        [SKIN, 'Lentiggini leggere e pelle chiarissima, quasi trasparente.', 'Lentiggini leggere.'],
        [BEARD, 'Viso ben rasato, mascella forte.', 'Mascella forte.'],
        // A shaven head is no beard.
        [BEARD, 'Testa rasata, viso duro, barba lunga.', 'Testa rasata, viso duro.'],
        [BEARD, 'Barba lunga, testa completamente rasata.', 'Testa completamente rasata.'],
        [BEARD, 'Capo rasato e mento rasato.', 'Capo rasato.'],
        [BEARD, 'Shaven head, a long beard.', 'Shaven head.'],
      ],
      'Barba corta.',
    );
  });

  it('keeps what is no part of a common face, before or after what goes', () => {
    check(
      [
        [SKIN, 'Viso duro, pelle rossa, corna curve e canini aguzzi.', 'Viso duro, corna curve e canini aguzzi.'],
        [SKIN, 'Viso affilato, corna ricurve, pelle rossa.', 'Viso affilato, corna ricurve.'],
        [SKIN, 'Pelle verde, zanne sporgenti.', 'Zanne sporgenti.'],
        [SKIN, 'Viso maturo, pelle chiara, tempie brizzolate.', 'Viso maturo, tempie brizzolate.'],
        [SKIN, 'Pelle azzurra con squame sul collo, benda nera.', 'Squame sul collo, benda nera.'],
        [SKIN, 'Pelle scura, tatuaggi tribali e piercing al labbro.', 'Tatuaggi tribali e piercing al labbro.'],
        [BEARD, 'Barba lunga, fino al collo, maschera di cuoio.', 'Maschera di cuoio.'],
        [SKIN, 'Sharp face, red skin, curved horns and fangs.', 'Sharp face, curved horns and fangs.'],
        [SKIN, 'Green skin, short tusks, scales down the neck.', 'Short tusks, scales down the neck.'],
        [SKIN, 'Pale skin, faded tattoos, black eyepatch.', 'Faded tattoos, black eyepatch.'],
        [BEARD, 'Greying temples, neat beard, leather mask.', 'Greying temples, leather mask.'],
      ],
      'Altro.',
    );
  });

  it('takes away the words that go with what it takes away, after it', () => {
    check(
      [
        [BEARD, 'Viso squadrato, barba corta e ben curata.', 'Viso squadrato.'],
        [SKIN, 'Pelle olivastra, quasi dorata, e zigomi alti.', 'Zigomi alti.'],
        [ALL, 'Barba corta e curata. Sorriso gentile.', 'Sorriso gentile.'],
        [BEARD, "Barba corta, un po' grigia, e occhi stanchi.", 'Occhi stanchi.'],
        [BEARD, 'Baffi sottili, ben curati; fronte alta.', 'Fronte alta.'],
        [SKIN, 'Zigomi alti, pelle ambrata, luminosa e vellutata, labbra piene.', 'Zigomi alti, labbra piene.'],
        [ALL, 'Mento deciso, lentiggini sul naso e sulle guance.', 'Mento deciso.'],
        [ALL, 'Oval face with freckles across the nose and cheeks.', 'Oval face.'],
        [BEARD, 'Square face, short beard but well groomed, bright eyes.', 'Square face, bright eyes.'],
        [BEARD, 'A long, thin face with stubble, a little unkempt.', 'A long, thin face.'],
        // An article starts something else.
        [SKIN, "Pelle chiara, un'aria severa e stanca.", "Un'aria severa e stanca."],
        [BEARD, 'Barba corta, un sorriso gentile e labbra sottili.', 'Un sorriso gentile e labbra sottili.'],
        [SKIN, 'Pale skin, slightly flushed, and a thin scar.', 'A thin scar.'],
      ],
      'Altro.',
    );
  });

  it('takes away the words that go with what it takes away, before it', () => {
    check(
      [
        [BEARD, 'Viso largo con una folta e lunga barba nera.', 'Viso largo.'],
        [BEARD, 'Viso largo con folta e lunga barba nera.', 'Viso largo.'],
        [BEARD, 'Folta e lunga barba nera, naso aquilino.', 'Naso aquilino.'],
        [BEARD, 'Strong jaw, a short, neat beard.', 'Strong jaw.'],
        [SKIN, 'Warm, freckled skin and a wide smile.', 'A wide smile.'],
        [BEARD, 'He has a thick, dark beard and kind eyes.', 'Kind eyes.'],
        [SKIN, 'Round face with fair, almost translucent skin and dimples.', 'Round face and dimples.'],
        // These tell of the face that was named before them.
        [BEARD, 'Viso ovale, allungato, barba corta.', 'Viso ovale, allungato.'],
        [BEARD, 'Viso segnato dal tempo e dalla barba incolta.', 'Viso segnato dal tempo.'],
      ],
      'Altro.',
    );
  });
});
