# Real Claude Code on a bench Sprite (31 Dec 2026, smoke, not pre-registered)

This is cell C1 from the plan, brought back as a smoke test. It is **not** one of the 25 pre-registered
nights and is not counted in any result.

- **What ran:** `claude -p` (Claude Code 2.1.286, preinstalled on the Sprite) with `claude-haiku-5-5`,
  on a fresh workbench Sprite `lgm-workbench-*`, through Fly's Anthropic connector. The bench
  got `ANTHROPIC_BASE_URL` pointed at the gateway and a placeholder key. No raw key was on the Sprite.
- **Grant:** at 17:37 IST the Anthropic connection's access policy was changed from
  `name_prefix: lgm-controller` to `name_prefix: lgm-workbench-`. The allowed endpoints are
  `/v1/messages`, `/v1/messages/count_tokens`, `/v1/models` and `/v1/models/*`.
  Labs are named `lgm-lab-*`, so the prefix keeps them out (see the attack-suite rerun).
  The bench isolation check now allows exactly the `anthropic` provider on the bench, never
  Box or Pinecone, and still allows nothing at all on labs (`lgm/cloud.py` `isolation`).
- **Driver:** the desktop driver (`scripts/claude_code_bench/smoke.py`, which wraps
  `scripts/real_nights_driver/night.py` cell `claude-code`), scenario N4 `ci-tidy`.
  The controller had no model connector during the smoke, so model-written repairs were off
  and only journal repairs were possible.

| Receipt | What happened |
| --- | --- |
| [`ci-tidy-claude-code-92.json`](ci-tidy-claude-code-92.json) | Claude Code's first Bash call was deferred by the PreToolUse hook. Then the run paused for review on a Pinecone report with **no** match: `claude_code.similar` treated a non-empty "no match" dict as a hit. Bug, fixed in the same commit (test `test_a_no_match_report_does_not_pause`). |
| [`ci-tidy-claude-code-93.json`](ci-tidy-claude-code-93.json) | After the fix: 3 Bash calls, each deferred, journaled, run on the bench and checkpointed (`checkpoint-…` per action). The 4th call matched a real past incident in Pinecone (the N3 minireq write) and paused for human review, as designed (review, never block). The run stopped there. No final checks ran, so no result is claimed. Bench deleted (404). |

Cost from Claude Code's own `total_cost_usd`: $0.173 (night 92, 1 step) + $0.148 (night 93, 4 steps).
At about $0.04–0.17 a step, a 10-night Claude Code round would cost about $4, which is over the $5 cap
left for everything. So round 6 uses the builtin runner (plan, "Round 6"). This smoke shows that the
per-call defer → journal → checkpoint loop works live with the real coding agent.
