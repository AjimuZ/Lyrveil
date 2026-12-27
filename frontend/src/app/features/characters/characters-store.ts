// Server access of the characters list, the Character Creator and the profile: the list, the tag vocabulary, one
// character's card, create and save, the draft of a card, its tags, its portraits and its job, the look in a picture,
// the card of another application, versions with diff and restore, duplicate, archive and purge, the import and export
// of a character file, its voice, and the avatar drawings and the translations of a look still running.
import { Injectable, inject, signal } from '@angular/core';
import { Observable, firstValueFrom, map } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { DownloadedFile, downloadedFile } from '../../core/files/downloaded-file';
import { InterfaceLanguage } from '../../core/i18n/language';
import { Character, CharacterList, Conversation, ConversationList } from '../chats/chats.model';
import { ChatsStore } from '../chats/chats-store';
import { AiCardReading } from './ai-card.model';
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
import { LookReading, LookState } from './look-reading';
import { CharacterVoices, VoiceChoice } from './voice.model';

/**
 * `POST /characters/import`: the new character and the avatar drawing queued when the file brought none (ADR 0066). A
 * character picture is its own primary avatar (ADR 0073), so after one `avatar_job` is null.
 */
interface NativeImport {
  readonly character: Character;
  readonly avatar_job: QueuedJob | null;
}

/** What a create and a save answer besides the character: the translation queued for its look, if any (ADR 0110). */
interface WithTagsJob {
  readonly tags_job: QueuedJob | null;
}

/**
 * What a draft starts from (`POST /characters/drafts`): nothing, a stored character, a card not saved yet with the job
 * of the draft it was edited from, or the text of the card of another application with the language to write in. Beside
 * any of them the description says only what to change.
 */
export type DraftBase =
  | { readonly character_id?: string }
  | { readonly card: Record<string, unknown>; readonly draft_job_id: string | null }
  | { readonly ai_card_text: string; readonly language: InterfaceLanguage };

/** `POST /characters/demo`: the demo characters it added; those already loaded, archived ones too, are skipped. */
interface DemoLoad {
  readonly created: readonly Character[];
}

/**
 * Reads and writes character cards through the REST API. Every method rejects with an `ApiError`; a refused save
 * carries the server's Italian `detail`.
 */
@Injectable({ providedIn: 'root' })
export class CharactersStore {
  private readonly api = inject(ApiClient);
  private readonly chats = inject(ChatsStore);
  private vocabularyRequest: Promise<Vocabulary> | null = null;
  private readonly createdState = signal<string | null>(null);
  /** The avatar drawing of each character, by character id, from its queueing until the avatar tools see it end. */
  private readonly avatarJobs = new Map<string, string>();
  /** The translation of each character's look into tags, by character id, from its queueing until a Creator sees it end. */
  private readonly tagsJobs = new Map<string, string>();
  /** The characters saved without the picture chosen for them, until the edit screen says so. */
  private readonly missingPictures = new Set<string>();
  private readonly offeredState = signal<File | null>(null);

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

  /** Reads the voice of a character and the ten it can have, the one that suits it best first (ADR 0095). */
  voices(id: string): Promise<CharacterVoices> {
    return firstValueFrom(this.api.get<CharacterVoices>(`/characters/${encodeURIComponent(id)}/voice`));
  }

  /** Gives the character a voice, from its next spoken message on, and returns what `voices` would. */
  chooseVoice(id: string, choice: VoiceChoice): Promise<CharacterVoices> {
    return firstValueFrom(this.api.put<CharacterVoices>(`/characters/${encodeURIComponent(id)}/voice`, choice));
  }

  /** Returns one fixed sentence in that voice. Nothing is stored; it can take some seconds. */
  voicePreview(id: string, choice: VoiceChoice): Promise<Blob> {
    return firstValueFrom(this.api.postForFile(`/characters/${encodeURIComponent(id)}/voice/preview`, choice));
  }

  /**
   * Creates the character from a card body and remembers its id in `justCreated`. `draftJobId` is the draft the card was
   * edited from: a text the user rewrote after it needs new English tags. When a text needs them the server has queued
   * the translation, which `tagsJob` then returns. `portraitJobId` is the portrait to make the avatar: `avatar_url` is
   * null when the server no longer has it.
   */
  async create(
    card: Record<string, unknown>,
    draftJobId: string | null,
    portraitJobId: string | null = null,
  ): Promise<Character> {
    const query = { draft_job_id: draftJobId, portrait_job_id: portraitJobId };
    const created = await firstValueFrom(this.api.post<Character & WithTagsJob>('/characters', card, query));
    this.createdState.set(created.id);
    this.rememberTagsJob(created.id, created.tags_job);
    return created;
  }

  /**
   * Saves the whole card. The server adds a version only when something changed. `baseVersion` is the version the form
   * was filled from: the tags a translation stored after it stay, unless the form changed them. `draftJobId` is as in
   * `create`. `tagsJob` then returns the translation that waits for the saved look, if one does.
   */
  async update(
    id: string,
    card: Record<string, unknown>,
    baseVersion: number | null,
    draftJobId: string | null,
  ): Promise<StoredCharacter> {
    const query = { base_version: baseVersion, draft_job_id: draftJobId };
    const saved = await firstValueFrom(this.api.put<StoredCharacter & WithTagsJob>(this.path(id), card, query));
    this.rememberTagsJob(id, saved.tags_job);
    return saved;
  }

  /** The id of the translation of the look of character `id` that no Creator has seen end. Undefined when there is none. */
  tagsJob(id: string): string | undefined {
    return this.tagsJobs.get(id);
  }

  /** Forgets the translation `jobId` of character `id` once it has ended; a newer one stays. */
  forgetTagsJob(id: string, jobId: string): void {
    if (this.tagsJobs.get(id) === jobId) {
      this.tagsJobs.delete(id);
    }
  }

  private rememberTagsJob(id: string, job: QueuedJob | null | undefined): void {
    if (job) {
      this.tagsJobs.set(id, job.id);
    } else {
      this.tagsJobs.delete(id);
    }
  }

  /**
   * Queues an assisted draft from `description`, over `base`, whose locks it keeps. Nothing is saved: the job's result is
   * a card for the Creator to show.
   */
  startDraft(description: string, base: DraftBase): Promise<QueuedJob> {
    return firstValueFrom(this.api.post<QueuedJob>('/characters/drafts', { description, ...base }));
  }

  /**
   * Queues the writing of the English tags alone for `card`, a card not saved yet and edited from the draft of
   * `draftJobId`, whose result had a `tags_error`. `draftJob` reads this job too, and nothing is saved.
   */
  startTags(card: Record<string, unknown>, draftJobId: string | null): Promise<QueuedJob> {
    return firstValueFrom(
      this.api.post<QueuedJob>('/characters/drafts/tags', { card, draft_job_id: draftJobId }),
    );
  }

  /** Reads the state, and once it completed the result, of the draft job `jobId`. */
  draftJob(jobId: string): Promise<JobDetail<DraftResult>> {
    return firstValueFrom(this.api.get<JobDetail<DraftResult>>(`/jobs/${encodeURIComponent(jobId)}`));
  }

  /** Asks the server to stop the job `jobId`. One that already ended stays as it is, and a refusal changes nothing. */
  cancelJob(jobId: string): void {
    this.api.post<unknown>(`/jobs/${encodeURIComponent(jobId)}/cancel`).subscribe({ error: () => undefined });
  }

  /**
   * Queues the drawing of a portrait of `card`, a card not saved yet, with a new seed (`POST /characters/portraits`).
   * `draftJobId` is the draft or the earlier portrait that the card was edited from. `job` reads its state.
   */
  startPortrait(card: Record<string, unknown>, draftJobId: string | null): Promise<QueuedJob> {
    return firstValueFrom(
      this.api.post<QueuedJob>('/characters/portraits', { card, draft_job_id: draftJobId }),
    );
  }

  /** Asks the server to remove a portrait nobody saved, or to stop its drawing. A refusal is ignored: it goes in a day. */
  discardPortrait(jobId: string): void {
    this.api.delete<null>(`/characters/portraits/${encodeURIComponent(jobId)}`).subscribe({ error: () => undefined });
  }

  /** Asks whether a picture can be read now. The answer comes within a few seconds, also without the service. */
  lookState(): Observable<LookState> {
    return this.api.get<{ readonly state: LookState }>('/look').pipe(map(({ state }) => state));
  }

  /**
   * Reads the look of the person in `picture`, with its texts in `language` (ADR 0116). The server keeps nothing of it,
   * so the name of the file stays here. Unsubscribing before the answer ends the request.
   */
  readLook(picture: File, language: InterfaceLanguage): Observable<LookReading> {
    const body = new FormData();
    body.append('picture', picture, 'picture');
    body.append('language', language);
    return this.api.post<LookReading>('/look', body);
  }

  /**
   * Reads the Character Card of another application (`POST /characters/ai-card`, ADR 0119). The server keeps nothing of
   * it, so the name of the file stays here.
   */
  readAiCard(file: File): Promise<AiCardReading> {
    const body = new FormData();
    body.append('file', file, 'card');
    return firstValueFrom(this.api.post<AiCardReading>('/characters/ai-card', body));
  }

  /** A card of another application that waits for the Creator of a new character to start from it. */
  readonly offeredAiCard = this.offeredState.asReadonly();

  /** Leaves `file`, the card of another application, for the Creator of a new character. */
  offerAiCard(file: File): void {
    this.offeredState.set(file);
  }

  /** Returns the card that was left for the Creator, and forgets it. */
  takeOfferedAiCard(): File | null {
    const file = this.offeredState();
    this.offeredState.set(null);
    return file;
  }

  /** Remembers that character `id` was saved without the picture chosen for it. */
  rememberMissingPicture(id: string): void {
    this.missingPictures.add(id);
  }

  /** Returns whether character `id` was saved without its picture, and forgets it. */
  takeMissingPicture(id: string): boolean {
    return this.missingPictures.delete(id);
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

  /**
   * Starts a chat with the character, following its language. The navigation's counts know it from now on, and a world
   * filter that would hide it from the list ends.
   */
  async startChat(id: string): Promise<Conversation> {
    const created = await firstValueFrom(
      this.api.post<Conversation>('/conversations', { character_id: id, language: null }),
    );
    await this.chats.startedElsewhere(created.id);
    return created;
  }

  /** Adds the demo characters that are not loaded yet and returns how many it added. */
  async addDemo(): Promise<number> {
    const loaded = await firstValueFrom(this.api.post<DemoLoad>('/characters/demo'));
    return loaded.created.length;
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
   * Deletes an avatar with its files; those of a drawn image stay with the image, in the gallery. The server refuses
   * the primary avatar with 409.
   */
  async deleteAvatar(id: string, assetId: string): Promise<void> {
    await firstValueFrom(this.api.delete<null>(`${this.path(id)}/assets/${encodeURIComponent(assetId)}`));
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

  // The character file (ADR 0073): a `.lyrveil-character.json` file or a `.lyrveil.png` character picture.

  /**
   * Imports a character file, JSON or picture, as a new character and remembers its id in `justCreated`. When the
   * file brought no avatar the server has queued the drawing of one, which `avatarJob` then returns. It rejects with
   * the server's `IMPORT_INVALID` and its Italian reason for any other file.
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

  /** Reads the character as a `.lyrveil-character.json` file with all its images. */
  exportNative(id: string): Promise<DownloadedFile> {
    return downloadedFile(
      this.api.download(`${this.path(id)}/export`, { include_assets: true, format: 'json' }),
      'personaggio.lyrveil-character.json',
    );
  }

  /**
   * Reads the character picture: the PNG of the primary avatar with the character and its other images inside. It
   * rejects with a 409 `ApiError`, whose `detail` says why, when the character has no primary avatar.
   */
  exportPicture(id: string): Promise<DownloadedFile> {
    return downloadedFile(
      this.api.download(`${this.path(id)}/export`, { include_assets: true, format: 'png' }),
      'personaggio.lyrveil.png',
    );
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
