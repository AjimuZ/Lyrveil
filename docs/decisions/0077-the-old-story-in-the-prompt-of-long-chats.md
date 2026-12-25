# ADR 0077: The old story has its place in the prompt of long chats

Status: accepted (2026-12-24). Amends: how a prompt chooses its summaries, delivered in P04.4
([Memory engine](../memory-engine.md#choosing-summaries-for-a-prompt)). Owner request of 2026-12-24: long-term coherence
matters most.

## Context
- A prompt gives block 6 a target of 600 tokens, up to 900 when the whole history fits. The choice took the newest
  level-0 summaries walking backward while they fit, and then a rollup, only if it cost at most 200 tokens.
- A summary may take up to 900 characters, and rollups use the same prompt as the chunks. At about 250 tokens each, two
  or three recent summaries fill the budget, and no rollup is ever under 200 tokens. The rollups were written and
  stored, but did not reach the model.
- The project's own rules were run over simulated chats, with chunks of 40 messages, a tail of 30 and every summary at
  250 tokens. The size is an assumption, not a measurement on real summaries. "Before" is the share of the summarized
  messages whose range reached the prompt; "after" is worked out by hand from the new rule.

  | Messages in the chat | Before, 600 tokens | After, 600 tokens | Before, 900 tokens | After, 900 tokens |
  | --- | --- | --- | --- | --- |
  | 300 | 33 % | 83 % | 50 % | 100 % |
  | 600 | 14 % | 36 % | 21 % | 43 % |
  | 1,000 | 8 % | 21 % | 12 % | 25 % |
  | 2,000 | 4 % | 35 % | 6 % | 43 % |

  What the summaries leave out reaches the character only when a stored memory shares words with the current message.

## Decision
- `choose_summaries` (`lyrveil/memory/summaries.py`) takes one summary of each level first: the newest level-0
  checkpoint, then the newest rollup of each level, from the highest down. The budget left closes the gaps from the
  recent end: earlier checkpoints of level 0, then of level 1 and above, each right before the one after it.
- Two chosen summaries never cover the same messages.
- The cap of 200 tokens on a rollup is gone: a rollup only has to fit the budget left.
- The budget, the chunk, the tail, the rollup rule and the summary prompt do not change.

## Alternatives
- A larger budget for block 6. Not taken here: 8,192 tokens also hold the card, the memories and the history, and the
  right share needs a measurement with real summaries.
- Rollups of at most 200 tokens. A shorter merge of four summaries loses more, and changes a prompt that has to be
  measured again on the GPU.
- One running summary rewritten at every step. Rejected already by the design: checkpoints are never overwritten, and
  each rewrite of a rewrite drifts.

## Consequences
- With 600 tokens and a rollup, the second newest level-0 summary gives its place to the old story, so a gap can open
  between the two. Gaps were already allowed, and the prompt assembly logs them.
- The text of a rollup now matters: until now nobody read it in a prompt. A wrong merge reaches the character.
- The first reply after the update processes the whole prompt once in the chats that have a rollup.
- Coverage counts message ranges, not remembered facts: a rollup tells 160 messages in the space of 40. Whether the
  character recalls more is not measured; it is the exit of [P21](../roadmap.md#p21-long-term-coherence).
- Tests: the unit tests of the choice were rewritten for the new rule. They passed on 2026-12-25.
