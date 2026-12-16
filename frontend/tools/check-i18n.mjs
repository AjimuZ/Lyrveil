// Catalog check of the frontend, run by `npm run lint` (ADR 0059): every interface language has the same entries.
//   1. src/i18n/en.json has exactly the keys of src/i18n/it.json, the reference catalog, in the same order.
//   2. An entry is plain text in both catalogs or plural forms in both, and plural forms always have `other`.
//   3. Each entry uses the same `{name}` placeholders in every form of both catalogs, so no value goes missing.
//   4. No value is empty.
//
// Usage: node tools/check-i18n.mjs. Exit status 0 when every rule holds, 1 otherwise, with one line per problem.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const PLACEHOLDER = /\{(\w+)\}/g;

/** The forms of one entry: the text itself, or the values of its plural forms. */
function forms(value) {
  return typeof value === 'string' ? [value] : Object.values(value);
}

/** The sorted set of placeholder names used by any form of an entry. */
function placeholders(value) {
  const names = new Set(forms(value).flatMap((form) => [...form.matchAll(PLACEHOLDER)].map((match) => match[1])));
  return [...names].sort().join(',');
}

/**
 * Returns the problems of catalog `other` (named `name`) against the reference catalog `reference`, as
 * "key: problem" lines in key order; an empty list when they agree. Never throws on well-formed JSON objects.
 */
export function compareCatalogs(reference, other, name = 'en') {
  const problems = [];
  const referenceKeys = Object.keys(reference);
  const otherKeys = Object.keys(other);
  for (const key of referenceKeys.filter((key) => !(key in other))) {
    problems.push(`${key}: missing from ${name}`);
  }
  for (const key of otherKeys.filter((key) => !(key in reference))) {
    problems.push(`${key}: in ${name} but not in it`);
  }
  const shared = referenceKeys.filter((key) => key in other);
  if (problems.length === 0 && shared.join('\n') !== otherKeys.join('\n')) {
    problems.push(`${name}: the keys are not in the order of it`);
  }
  for (const key of shared) {
    const [a, b] = [reference[key], other[key]];
    if (typeof a !== typeof b) {
      problems.push(`${key}: plain text in one catalog and plural forms in the other`);
      continue;
    }
    for (const [catalog, value] of [['it', a], [name, b]]) {
      if (typeof value !== 'string' && typeof value.other !== 'string') {
        problems.push(`${key}: the plural forms in ${catalog} have no "other"`);
      }
      if (forms(value).some((form) => typeof form !== 'string' || form.trim() === '')) {
        problems.push(`${key}: an empty value in ${catalog}`);
      }
    }
    if (placeholders(a) !== placeholders(b)) {
      problems.push(`${key}: placeholders {${placeholders(a)}} in it but {${placeholders(b)}} in ${name}`);
    }
  }
  return problems;
}

/** Reads both catalogs of the frontend at `root` and compares them. */
export function checkCatalogs(root) {
  const read = (file) => JSON.parse(readFileSync(join(root, 'src', 'i18n', file), 'utf8'));
  return compareCatalogs(read('it.json'), read('en.json'));
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const problems = checkCatalogs(fileURLToPath(new URL('..', import.meta.url)));
  for (const problem of problems) {
    console.log(problem);
  }
  console.log(`Catalog check: ${problems.length} problem(s)`);
  process.exitCode = problems.length === 0 ? 0 : 1;
}
