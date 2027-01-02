# u-c3: dialogs, night tags, footer, header tags, replay notice

Screenshots of the built desk (`python -m lgm serve`), at 1440×900 and 375×812. The numbers match the critique items.

- **08, the part sheets** (`08-dialog-*`): the sheet is linen, held on by the page's running stitch. The part number and the "Try it" and "Receipt" heads are small woven labels sewn onto a running-stitch seam. Inputs sit on a dashed stitch line, buttons carry an inner stitch, and radios are stitched rings filled with satin when picked. The pager names each part (Labs, Memory, Case files, Approval, Voice, Agent). On a phone, only the open part is named and the others are stitched rings.
- **12, the nights** (`12-nights-*`): each card now shows its embroidered tag by default, not the terminal screenshot. Hover or keyboard focus shows the line the night's receipt ends on (`"phase": "…"`) in large type. A touch screen has no hover, so the line sits under the tag (`12-nights-touch-375`).
- **16, the quote wall** (`16-17-footer-*`): every journal line appears in exactly one row. The longest line is paired with the shortest, so each row runs wider than the screen. The line with the raw incident id is gone, along with a near-duplicate "Workbench changed" line.
- **17, plain text controls** (`16-17-footer-*`, `17-18-header-*`): the footer links are white-thread slab wordmarks on a running-stitch line. The header's Sound and Ugly sweater toggles are woven tags: a stitched outline when off, a navy woven label when on. All of them are still real links and buttons, with the dashed focus ring.
- **18, the replay notice** (`17-18-header-replay-open-*`, `18-replay-folded-*`): on a recorded copy, the notice folds into the woven REPLAY tag in the header after the reader dismisses it or scrolls 240 px. The tag opens it again (`aria-expanded`). The live desk shows neither the notice nor the tag.

Checks in `web/e2e/desk.spec.ts`:

- the replay tag folds and reopens the notice;
- the night tag is the default face, and the receipt line shows on hover and on focus;
- the pager names every part;
- the quote wall shows each line once.
