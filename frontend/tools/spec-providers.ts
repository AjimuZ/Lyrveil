// What every Angular spec finds provided: the Italian catalog, which main.ts loads in the app.
import italian from '../src/i18n/it.json';
import { ITALIAN_CATALOG } from '../src/app/core/i18n/translator';

export default [{ provide: ITALIAN_CATALOG, useValue: italian }];
