// Shapes of `GET` and `PATCH /settings` (docs/api.md, Messages; docs/configuration.md, Application settings). The
// committed OpenAPI document does not name these schemas; once it does, replace these interfaces with the generated
// types.

/** `GET /settings`: the application settings the backend has so far. */
export interface AppSettings {
  readonly 'app.diagnostic_mode': boolean;
  /** Characters live in real time (ADR 0061): on by default. */
  readonly 'chat.real_time': boolean;
  /** Characters may write first (ADR 0020), in the chats whose own switch is on too: off by default. */
  readonly 'proactive.enabled': boolean;
  /** The most messages of that kind of all chats together in a day, 1 to 24: 6 by default. */
  readonly 'proactive.max_per_day_global': number;
  /** A chat message that asks for a photo gets one: on by default. */
  readonly 'images.auto_detect_requests': boolean;
}

/** The body of `PATCH /settings`: only the keys present change, and the server refuses any other key with 422. */
export type AppSettingsPatch = Partial<AppSettings>;
