# ADR 0087: The find bar searches the whole chat

Status: accepted (2026-12-24). Amends: [ADR 0043](0043-windowed-message-list-without-cdk-virtual-scroll.md) (the find
bar searches the loaded messages) and [ADR 0057](0057-obsidian-bloom-2.md) (search on the server is left out).

## Context
- **Cerca nella chat** looked only at the messages the page had loaded, 50 at first. "Nessun risultato" was often wrong
  in a long chat, and the count was never the count of the chat.
- `GET /conversations/{id}/search` existed and no screen called it. It matched whole words, so "dom" did not find
  "domani" and an emoji found nothing; it gave at most 200 messages and no total.
- The page holds one unbroken run of messages that ends at the newest one. The read mark, the alternatives of the latest
  reply, the announcer and the messages being sent all rely on that end.

## Decision
- The server finds the matches. The route answers the `seq` of every message of the chat that contains the text, and no
  text. The bar's total is the length of that list.
- A message matches when it contains the text as one piece, as the bar already did: a part of a word, a phrase or an
  emoji. Case, accents, the shape of the apostrophe and the selector some keyboards add to an emoji do not count.
- The newest match is the current one at first. When the current match is not loaded, the page loads the history back to
  20 numbers before it, 200 messages a request, and adds it to the list in one change. Then it scrolls to the match.
- Another step or a closed bar moves or ends that load. A load that fails keeps what it has, and the next step goes on
  from there.
- The search is repeated when a message is sent, finished, edited or deleted. The reader stays on the message where
  they are.
- The bar says **Cerco…** until the match can be shown and **Ricerca fallita** when the search failed, never "Nessun
  risultato" before the answer.

## Alternatives
- A second window of messages around the match, with a gap before the newest ones. Rejected: everything that relies on
  the end of the list would need a rule for the gap.
- The full-text index `message_fts`. Rejected for this route: it holds whole words. The chat list still uses it.
- Loading the whole chat to search it in the browser. Rejected: every search would pay for the longest one.

## Consequences
- The server reads every text of the chat for each search. Preparing 10,000 messages of 250 characters for the
  comparison took about 150 ms in a benchmark of that function alone. The page waits 250 ms after the last key.
- A jump to the start of a chat of 10,000 messages is 50 requests, and the page then keeps those messages, as after
  scrolling there. The list draws only the rows near the screen (ADR 0043).
- From the newest match, Enter goes on with the oldest one, so the first Enter in a long chat can load all of it.
- A photo that finishes loading above the match can push it down in a browser without scroll anchoring, such as Safari.
- The words of a reply that is still streaming are found up to its last save.
- The typed text travels in the address, so nginx logs requests without their query string
  ([Security](../security.md)).
- Tests: T-MSG-14, at the integration, unit and end-to-end levels. They were written and have not run.
