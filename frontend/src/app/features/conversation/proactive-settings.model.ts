// Shapes of `GET` and `PATCH /conversations/{id}/proactive` (docs/api.md, Conversations; docs/scheduler.md, Per-conversation
// settings). The committed OpenAPI document does not name these schemas; once it does, replace these interfaces with the
// generated types.

/** Why a character may write first. `scheduled_message` is a message the user plans, which no screen can do yet. */
export type ProactiveKind = 'scheduled_message' | 'inactivity_check' | 'follow_up' | 'contextual_initiative';

/** What happens at the next start to a message that fell due while Lyrveil was off. */
export type MissedPolicy = 'skip' | 'deliver_once' | 'next_window';

/** A span of the local day in which a message may arrive, as `HH:MM`; one whose `from` is after its `to` crosses midnight. */
export interface ProactiveWindow {
  readonly from: string;
  readonly to: string;
}

/** The proactive settings of one chat. The server refuses a value out of its range with 422. */
export interface ProactiveSettings {
  readonly enabled: boolean;
  /** 60 to 10080. */
  readonly min_interval_minutes: number;
  /** 1 to 6. */
  readonly max_per_day: number;
  /** 1 to 5: after this many messages without an answer the character waits for the user. */
  readonly max_unanswered: number;
  /** 1 to 4 windows, each with two different times. */
  readonly windows: readonly ProactiveWindow[];
  /** 1 to 720: how long a silence lasts before it is a reason to write. */
  readonly inactivity_hours: number;
  /** At least one. */
  readonly kinds: readonly ProactiveKind[];
  readonly missed_policy: MissedPolicy;
}

/** The body of the `PATCH`: only the fields present change, and a list replaces the stored one. */
export type ProactiveSettingsPatch = Partial<ProactiveSettings>;
