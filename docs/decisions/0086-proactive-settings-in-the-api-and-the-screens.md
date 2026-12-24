# ADR 0086: The proactive settings in the API and the screens

Status: accepted (2026-12-24). Amends: [ADR 0020](0020-proactive-messages-default-off.md) (what a switch-off does to the
events that wait) and [ADR 0057](0057-obsidian-bloom-2.md) (its Deviations left both proactive controls out).

## Context
- ADR 0020 gives proactive messages two switches, both off by default, and limits. The scheduler reads them since P07.1,
  but nothing writes them, so no user could turn the feature on. ADR 0057 drew no control because no route existed.
- An event can wait for hours, held back by quiet hours or by a limit. Once a user can switch off and on again, that
  event would be sent weeks later, for a reason that is gone.

## Decision
- **Routes.** `GET` and `PATCH /conversations/{id}/proactive` read and change the settings of a chat. `GET` and `PATCH
  /settings` gain `proactive.enabled` and `proactive.max_per_day_global`. A `PATCH` changes only the fields it names. The
  ranges stay in one model, the one the scheduler reads.
- **Two switches.** Switching a chat on does not switch the global setting on. The chat says when the global one is off
  and links to **Impostazioni**.
- **What waits is forgotten.** Switching a chat off, switching the global setting off, or taking a kind out of `kinds`
  deletes the `pending` events the scheduler made for it. So does a longer `inactivity_hours`, for the event about the
  silence, and archiving the chat or its character. An event the user made stays.
- **The rules hold until the message arrives.** A run checks the switches, the reasons, the silence, the chat and the
  hours when it starts and again when it delivers. A message that is no longer allowed is thrown away. In quiet hours its
  event waits again for the next window. A job left from before a restart follows the missed-event policy.
- **Screens.** **Impostazioni** has the global switch and the daily maximum. The **Chat** tab of the details has the
  switch of the chat and, while it is on, its rules as menus whose choice is saved at once. The menu of the chat has
  **Non scrivermi per primo** while the chat is on.
- The screens do not offer the kind `scheduled_message`, since nothing creates such an event yet, and keep it as stored.
  They edit the stored windows, normally one, and add none; the API takes 1 to 4.

## Alternatives
- Ending the waiting events as `cancelled`. Rejected: an event counts as created in any status, so an ended one would
  keep the same silence or open thread from being considered after a new switch-on.
- Letting a message already being written arrive. Rejected: the screens say that none arrives after a switch-off or
  outside the chosen hours, and a job can wait for a whole night between the two.
- One switch for both. Rejected: ADR 0020 wants two, and a global switch-off must not lose the choice of each chat.
- Waiting some hours after a switch-on. Rejected: the user has just asked for it, and every limit still applies.
- Number fields with a save button. Rejected: they need a draft, its checks and a way to lose it, for values that have
  few sensible choices.

## Consequences
- A user can configure proactive messages (AC-17). No proactive message of a real model has been read yet, so its
  quality, and the phone rule in it, are not measured.
- A chat that has been silent for longer than its limit can get a message soon after the switch-on.
- A message being written when the user switches off, or when quiet hours begin, costs the model's work for nothing.
- `contextual_initiative` uses only the window that starts first, so other windows, which only the API can add, never
  get those messages.
- Tests: T-SCH-08. They were written and have not run.
