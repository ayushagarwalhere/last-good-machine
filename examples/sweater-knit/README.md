# Knit canvas: ladder and gold pick-up (31 Dec 2026)

Screenshots of `lgm/web` served as the static replay (`index.html?replay`), Edge via Playwright, after the night plays.

- `knit-1366.png`, `knit-390.png`: the featured real night (repaired, receipt says applied). The culprit's column
  laddered when it dropped; the hook picked the rungs back up in gold.
- `knit-1366-reduced.png`: `prefers-reduced-motion: reduce`, final state drawn once, no hook animation.
- `unrepaired-1366.png`: **test fixture, not a real night**: the same replay with `application` removed in the
  browser. The ladder stays open and no gold is drawn (canvas gold pixel count 0; repaired: 363).

The canvas is `aria-hidden`; the stitch buttons keep their labels, focus order and arrow keys.
Gold is drawn only by `fabricPickUp`, which returns unless the run's repair was applied
(`tests/test_web_static.py::test_gold_pick_up_only_on_repaired_nights`). The cast-on stitch is lime, not gold.

## FROG IT and the Machine (31 Dec 2026, evening)

Same replay, same Edge/Playwright capture, whole viewport this time.

- `frog-1366.png`: 6.8 s in, the rewind step. Both rewinds in the receipt were tested and rejected, so the step plays:
  stitches 1–13 unravel into a yarn heap under the scarf (canvas only), the tags read FROGGED, the Machine is aghast.
  The next step puts the scarf back: the frogging happened in a throwaway lab, not on the bench. No rewind in a
  receipt, no frog step (`tests/test_web_static.py::test_frog_only_with_a_tested_rewind_and_machine_is_decoration`).
- `machine-1366.png`, `machine-390.png`: finished night. Gold pick-up (canvas gold pixels 363 and 102), Machine beaming
  because both final checks passed. First screen is now headline, Machine, scarf, run-id hem, baubles, tags and buttons;
  the ledger, honesty line and morning note moved under the fork tree, which sits right below the first screen
  (button "↓ see every lab it knitted").
- `machine-1366-reduced.png`: reduced motion: final state at once, no frog animation, no bob or snooze.
- `unrepaired-machine-1366.png`: **test fixture, not a real night** (same replay with `application` removed in the
  browser): gold pixels 0, Machine stays aghast.

Stitch faces no longer cut off: underscores and extensions are dropped and three long names are shortened
(requirements → reqs, CHANGELOG → changes); the full path stays in each stitch's label and popover.
