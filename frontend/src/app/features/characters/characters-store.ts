// Server access of the characters list, the Character Creator and the profile: the list, the tag vocabulary, one
// character's card, create and save, the assisted draft and its job, versions with diff and restore, duplicate,
// archive and purge, and the avatar drawings still running.
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { Character, CharacterList, Conversation, ConversationList } from '../chats/chats.model';
import { AssetList, CharacterAsset, CropRect } from './asset.model';
import {
  DraftResult,
  JobDetail,
  QueuedJob,
  StoredCharacter,
  VersionDiff,
  VersionList,
  VersionSummary,
  Vocabulary,
  VocabularyList,
} from './card.model';
import { CardFormat, CardImport, fileNameFrom } from './card-import.model';

/** `POST /characters/import`: the new character and the avatar drawing queued when the file brought none (ADR 0066). */
interface NativeImport {
  readonly character: Character;
  readonly avatar_job: QueuedJob | null;
}

/** `POST /characters` with `import_id`: the new character and the avatar drawing queued when the card brought none. */
type SavedImport = Character & { readonly avatar_job: QueuedJob | null };

/** A file the server answered: its bytes and the name it proposed. */
export interface DownloadedFile {
  readonly blob: Blob;
  readonly name: string;
}

/** The part of a scenario that the export's choice shows. */
export interface ScenarioChoice {
  readonly id: string;
  readonly title: string;
  readonly opening_message: string;
}

/**
 * Reads and writes character cards through the REST API. Every method rejects with an `ApiError`; a refused save
 * carries the server's Italian `detail`.
 */
@Injectable({ providedIn: 'root' })
export class CharactersStore {
  private readonly api = inject(ApiClient);
  private vocabularyRequest: Promise<Vocabulary> | null = null;
  private readonly createdState = signal<string | null>(null);
  /** The avatar drawing of each character, by character id, from its queueing until the avatar tools see it end. */
  private readonly avatarJobs = new Map<string, string>();

  /** The id of the character the Creator just created, until the edit screen shows its notice. */
  readonly justCreated = this.createdState.asReadonly();

  /** Returns the tag vocabulary. It is requested once; a failed request is forgotten, so the next call retries. */
  vocabulary(): Promise<Vocabulary> {
    this.vocabularyRequest ??= firstValueFrom(this.api.get<VocabularyList>('/characters/vocabulary')).then(
      (list) => new Vocabulary(list.items),
      (failure: unknown) => {
        this.vocabularyRequest = null;
        throw failure;
      },
    );
    return this.vocabularyRequest;
  }

  /**
   * Lists the characters in `status`, newest update first, each with its job and the thumbnail of its primary avatar
   * when it has them (`GET /characters`).
   */
  async list(status: Character['status'] = 'active'): Promise<readonly Character[]> {
    const list = await firstValueFrom(this.api.get<CharacterList>('/characters', { status }));
    return list.items;
  }

  load(id: string): Promise<StoredCharacter> {
    return firstValueFrom(this.api.get<StoredCharacter>(`/characters/${encodeURIComponent(id)}`));
  }

  /** Creates the character from a card body and remembers its id in `justCreated`. */
  async create(card: Record<string, unknown>): Promise<Character> {
    const created = await firstValueFrom(this.api.post<Character>('/characters', card));
    this.createdState.set(created.id);
    return created;
  }

  /** Saves the whole card. The server adds a version only when something changed. */
  update(id: string, card: Record<string, unknown>): Promise<StoredCharacter> {
    return firstValueFrom(this.api.put<StoredCharacter>(`/characters/${encodeURIComponent(id)}`, card));
  }

  /**
   * Queues an assisted draft from `description`; with `characterId` it rewrites that character's card and keeps its
   * locks. Nothing is saved: the job's result is a card for the Creator to show.
   */
  startDraft(description: string, characterId: string | null): Promise<QueuedJob> {
    return firstValueFrom(this.api.post<QueuedJob>('/characters/drafts', { description, character_id: characterId }));
  }

  /** Reads the state, and once it completed the result, of the draft job `jobId`. */
  draftJob(jobId: string): Promise<JobDetail<DraftResult>> {
    return firstValueFrom(this.api.get<JobDetail<DraftResult>>(`/jobs/${encodeURIComponent(jobId)}`));
  }

  /** Lists the versions of a character, newest first. */
  async versions(id: string): Promise<readonly VersionSummary[]> {
    const list = await firstValueFrom(this.api.get<VersionList>(`${this.path(id)}/versions`));
    return list.items;
  }

  /** Compares two versions field by field. */
  diff(id: string, from: number, to: number): Promise<VersionDiff> {
    return firstValueFrom(this.api.get<VersionDiff>(`${this.path(id)}/versions/${from}/diff/${to}`));
  }

  /** Appends a version holding the card of `versionNo` and returns the character. */
  restore(id: string, versionNo: number): Promise<StoredCharacter> {
    return firstValueFrom(this.api.post<StoredCharacter>(`${this.path(id)}/versions/${versionNo}/restore`));
  }

  /** Lists the active conversations of one character, in the order of the chat list. */
  async conversations(id: string): Promise<readonly Conversation[]> {
    const list = await firstValueFrom(this.api.get<ConversationList>('/conversations', { character_id: id }));
    return list.items;
  }

  /** Starts a chat with the character, following its language. */
  startChat(id: string): Promise<Conversation> {
    return firstValueFrom(this.api.post<Conversation>('/conversations', { character_id: id, language: null }));
  }

  /** Copies the card into a new active character; conversations and memories are not copied. */
  duplicate(id: string): Promise<Character> {
    return firstValueFrom(this.api.post<Character>(`${this.path(id)}/duplicate`));
  }

  archive(id: string): Promise<Character> {
    return firstValueFrom(this.api.post<Character>(`${this.path(id)}/archive`));
  }

  unarchive(id: string): Promise<Character> {
    return firstValueFrom(this.api.post<Character>(`${this.path(id)}/unarchive`));
  }

  /**
   * Deletes the character for good with all its chats, pictures and memories (`POST /characters/{id}/purge`, no body).
   * Nothing can restore it. Rejects with a 409 `ApiError` while a job of the character is running.
   */
  async purge(id: string): Promise<void> {
    await firstValueFrom(this.api.post<null>(`${this.path(id)}/purge`));
  }

  /** Lists the live avatars of a character, newest first. */
  async avatars(id: string): Promise<readonly CharacterAsset[]> {
    const list = await firstValueFrom(this.api.get<AssetList>(`${this.path(id)}/assets`, { kind: 'avatar' }));
    return list.items;
  }

  /** Uploads an image as an avatar (multipart). The first avatar becomes the primary one on the server. */
  uploadAvatar(id: string, file: File): Promise<CharacterAsset> {
    const body = new FormData();
    body.append('kind', 'avatar');
    body.append('file', file, file.name);
    return firstValueFrom(this.api.post<CharacterAsset>(`${this.path(id)}/assets`, body));
  }

  /** Saves a square of an avatar as a new 512 x 512 avatar; the original stays. */
  cropAvatar(id: string, assetId: string, rect: CropRect): Promise<CharacterAsset> {
    return firstValueFrom(
      this.api.post<CharacterAsset>(`${this.path(id)}/assets/${encodeURIComponent(assetId)}/crop`, rect),
    );
  }

  /** Makes the avatar the only primary one. */
  setPrimaryAvatar(id: string, assetId: string): Promise<CharacterAsset> {
    return firstValueFrom(
      this.api.post<CharacterAsset>(`${this.path(id)}/assets/${encodeURIComponent(assetId)}/primary`),
    );
  }

  /**
   * Queues the drawing of an avatar through the shared image job (`POST /characters/{id}/assets/generate`) and returns
   * the job. When it completes the image joins the avatars; it is the primary one only if the character had none.
   */
  async generateAvatar(id: string): Promise<QueuedJob> {
    const accepted = await firstValueFrom(
      this.api.post<{ readonly job: QueuedJob }>(`${this.path(id)}/assets/generate`, { purpose: 'avatar' }),
    );
    this.avatarJobs.set(id, accepted.job.id);
    return accepted.job;
  }

  /**
   * The id of the avatar drawing of character `id` that no avatar tools have seen end: one an import queued (ADR 0066)
   * or one `generateAvatar` queued before its screen was left. Undefined when there is none.
   */
  avatarJob(id: string): string | undefined {
    return this.avatarJobs.get(id);
  }

  /** Forgets the avatar drawing `jobId` of character `id` once it has ended; a newer drawing stays. */
  forgetAvatarJob(id: string, jobId: string): void {
    if (this.avatarJobs.get(id) === jobId) {
      this.avatarJobs.delete(id);
    }
  }

  /** Reads the state of a job by id: its status, the stage it runs, and the Italian reason when it failed. */
  job(jobId: string): Promise<JobDetail> {
    return firstValueFrom(this.api.get<JobDetail>(`/jobs/${encodeURIComponent(jobId)}`));
  }

  // Character cards (P10): the import and its preview, saving it, and the export files.

  /** Sends a card file (JSON or PNG) to be read. Nothing becomes a character until `createFromImport`. */
  importCard(file: File): Promise<CardImport> {
    const body = new FormData();
    body.append('file', file, file.name);
    return firstValueFrom(this.api.post<CardImport>('/characters/imports', body));
  }

  /** Reads a stored import again, with the state of its conversion. */
  cardImport(importId: string): Promise<CardImport> {
    return firstValueFrom(this.api.get<CardImport>(`/characters/imports/${encodeURIComponent(importId)}`));
  }

  /** Queues the structured conversion of an import; follow it with `cardImport`. */
  startConversion(importId: string): Promise<QueuedJob> {
    return firstValueFrom(
      this.api.post<QueuedJob>(`/characters/imports/${encodeURIComponent(importId)}/conversion`),
    );
  }

  /**
   * Saves the reviewed card of an import as a new character in one transaction (avatar, source and, with
   * `createScenarios`, the scenarios of the greetings). It remembers the id in `justCreated`, like `create`, and the
   * avatar drawing the server queued when the card brought no avatar, which `avatarJob` then returns.
   */
  async createFromImport(card: Record<string, unknown>, importId: string, createScenarios: boolean): Promise<Character> {
    const body = { ...card, import_id: importId, create_scenarios: createScenarios };
    const created = await firstValueFrom(this.api.post<SavedImport>('/characters', body));
    this.createdState.set(created.id);
    this.rememberAvatarJob(created.id, created.avatar_job);
    return created;
  }

  /**
   * Imports a `lyrveil.character` file as a new character. When the file brought no avatar the server has queued the
   * drawing of one, which `avatarJob` then returns.
   */
  async importNative(file: File): Promise<Character> {
    const body = new FormData();
    body.append('file', file, file.name);
    const imported = await firstValueFrom(this.api.post<NativeImport>('/characters/import', body));
    this.createdState.set(imported.character.id);
    this.rememberAvatarJob(imported.character.id, imported.avatar_job);
    return imported.character;
  }

  private rememberAvatarJob(id: string, job: QueuedJob | null | undefined): void {
    if (job) {
      this.avatarJobs.set(id, job.id);
    }
  }

  /** Reads the card of `format` for a character, with the scenarios that become its greetings. */
  exportCard(id: string, format: CardFormat, scenarioIds: readonly string[]): Promise<DownloadedFile> {
    return this.file(this.api.download(`${this.path(id)}/card`, { format, scenario_ids: scenarioIds }), 'card');
  }

  /** Reads the character as a `lyrveil.character` file. */
  exportNative(id: string): Promise<DownloadedFile> {
    return this.file(this.api.download(`${this.path(id)}/export`), 'personaggio.lyrveil-character.json');
  }

  /**
   * Reads the card an imported character came from, exactly as stored. It rejects with a 404 `ApiError` for a character
   * that was not imported.
   */
  originalCard(id: string): Promise<DownloadedFile> {
    return this.file(this.api.download(`${this.path(id)}/source`), 'card-originale.json');
  }

  /** Lists the active scenarios usable with the character: its own and those for any character. */
  async scenariosOf(id: string): Promise<readonly ScenarioChoice[]> {
    const list = await firstValueFrom(
      this.api.get<{ readonly items: readonly ScenarioChoice[] }>('/scenarios', { character_id: id, status: 'active' }),
    );
    return list.items;
  }

  private async file(request: ReturnType<ApiClient['download']>, fallbackName: string): Promise<DownloadedFile> {
    const response = await firstValueFrom(request);
    return {
      blob: response.body ?? new Blob([]),
      name: fileNameFrom(response.headers.get('Content-Disposition'), fallbackName),
    };
  }

  private path(id: string): string {
    return `/characters/${encodeURIComponent(id)}`;
  }

  /** Returns whether `id` was just created, and forgets it so a reload does not show the notice again. */
  takeCreated(id: string): boolean {
    const created = this.createdState() === id;
    if (created) {
      this.createdState.set(null);
    }
    return created;
  }
}
