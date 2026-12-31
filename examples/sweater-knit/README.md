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
