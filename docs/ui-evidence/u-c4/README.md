# u-c4: night walk, movie block, story panels, spacing, thread

Screenshots of `python -m lgm serve` at 1440x900 (`d-`) and 375x812 (`m-`). Plain files show the finished page
(reduced motion, everything sewn). `*-motion` files are the pinned night walk with motion on, at cast-on, at the
bisect and at the end. `before-*` are the same parts before this change.

- **Night walk** (`d-walk`, `m-walk`, `*-walk-*-motion`): the ten actions sit on a running-stitch seam from the
  first frame. Each lab is an embroidered patch (twill, a satin edge in its verdict's colour, a running stitch
  inside) hanging from its checkpoint by a fork thread. The fork threads and the gold re-stitch were invisible
  before, because their reveal mask had no stroke. The two checks, the care label, the owner's stamp and the
  fix list are woven labels. The stage is about 18% shorter, and at cast-on the empty patches are chalked in.
- **Movie** (`d-film`, `m-film`): the "film is being cut" poster is gone. PLAY plays the recorded night walk
  until a film exists, and the note under it gives the night's recorded date. A CSS mask on the container
  closes the hill into one patch with a rough edge (the art file is unchanged).
- **Story** (`d-story`, `d-grid`, `m-story`, `m-grid`): the quotes run across. Only the dates, NIGHT 9 and the
  two-word `"labs_forked": 9` still run down. Panel #1's right half holds the task and the night's woven label
  (model, actions and times, checked against the raw receipt in `content.test.ts`).
- **Spacing**: every section uses one step above and below (`--sec`: 56 artboard px, 40 px on a phone).
- **Thread**: once a drawing finishes, its thread fades over 200 ms by the clock and is removed (e2e: under
  400 ms). A scrubbed drawing lets go of its thread 150 ms after the scroll stops. On touch screens only the
  needle shows, with no rope over the text.
