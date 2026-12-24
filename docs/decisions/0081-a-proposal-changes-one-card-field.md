# ADR 0081: A proposal changes one field of the card

Status: accepted (2026-12-24). Amends: the planned `POST /memories/{id}/apply-to-profile` ([API](../api.md#memory)), and
what the invalidation after a message change does with an applied proposal, delivered in P04.7.

## Context
- When a chat says that the character is different from now on ("d'ora in poi hai la barba"), the extraction stores an
  `identity_candidate` memory. No prompt shows it, so nothing happens and the user is not told. The design had a tab,
  **Proposte**, and a route, and neither was built.
- The memory is free text with a subject and a value that the model chose. The card has fields. Nothing says which one
  the text is about.
- `CharacterService.apply_proposal`, delivered in P03.1b, takes a whole card and keeps what is locked without a word.

## Decision
- A proposal changes one field, which the user chooses in a closed list: first and last name, age, occupation, setting,
  narrative identity, one more trait, and the seven texts of the look. Fixed rules, with no call to a model, fill the
  form from the memory: its subject, a clear adult age, or a value that is exactly a tag of the photos or its Italian
  name. A memory that no rule recognizes gets no field and the user picks one: the list never guesses.
- The box holds what will be stored. For a description it starts from the text the card has, with the new one after it,
  and the server writes what the user leaves there. It never merges.
- **Usa anche nelle foto** adds the English tag to the visual identity, only when the value is exactly a known tag, only
  in the field that holds it, and never for a memory that denies it ("non porta più la barba"). A fifth tag in a list is
  refused.
- A locked field is refused with the reason. So is a field that changed since the user read the page: the request
  carries the text that was shown, and the form comes back with the new one.
- Applying writes one version of the card with actor `proposal` and closes the memory in the same transaction. The card
  goes through the checks of every save, with the age floor and the content guard. A refusal leaves the card and the
  memory as they were. When the card says it already, no version is written and the memory closes all the same.
- A closed proposal is `superseded`, with a revision by `user` and the reason `applied_to_profile`, and leaves a
  tombstone. A later edit or deletion of its messages does not touch it: the card no longer rests on them.
- **Ignora** deletes the memory as **Elimina** does, and its tombstone stops the same messages from proposing it again.
  A later message can.

## Alternatives
- Apply without asking when the rules are sure. The card belongs to the user, and one sentence would change every chat
  of the character.
- Ask the text model for the field and the value. It costs a job, it can be wrong with confidence, and the user would
  review the answer all the same.
- Send the whole card from the page to `apply_proposal`. A page left open would undo newer changes of the other fields.
- A "refused" status. A refused text has no use, and the status needs a migration.
- Put the tab in the character profile. The messages that explain a proposal are in the Memory Studio.

## Consequences
- The card is one for all the chats of the character. The tab says so.
- Older memories, summaries and messages that say the opposite are not touched, so the character can still quote them.
- A memory that denies something does not remove a tag from the photos. The user does it in the card.
- The text of a proposal that was corrected in **Ricordi** changes, its value does not, so the form can start from the
  old value.
- How often a real model gives a subject and a value that the rules know is not measured. Without them the user chooses
  the field.
- To go back, the user restores the earlier version in the profile. The proposal stays closed.
- `CharacterService.apply_proposal` still has no caller in the application.
- No migration, no change of a prompt and no call to a model.
- Tests: T-MEM-27 and T-CON-12, with unit tests of the store, the form and the tab. They were written and have not run.
