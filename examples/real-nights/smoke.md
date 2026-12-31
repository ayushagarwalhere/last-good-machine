Scripted sample night (`lgm/fixture.py`, culprit `rm .local/bin/lgm-report`, 6 actions), run `run-72318fc6d5c8`,
31 Dec 2026 03:05–03:13 IST, to check the new Sprites code before any real night:

- **Deny-all set once:** one `POST /policy/network` on the workbench, read back as deny-all.
- **Labs born deny-all:** all 10 labs read back deny-all right after the fork (`policy_inherited: true`);
  the per-lab POST fallback was never needed. Each lab's own egress probe was also refused.
- **Fewer labs:** the new bisect used 5 lab tests (bisect 2, confirm good, confirm bad, replay of the
  culprit) and found action 4. The whole recovery (5 investigation labs, 2 rewind previews, 2 repair
  verifications, 1 known-good read) forked **10 labs, down from 16** in `run-b7bb1cc2c5fb` (30 Dec).
- **Recovery:** both rewinds rejected (the invoice check failed), helper restored, both checks green,
  phase `repaired`, incident `incident-70239ede7b40`.
- **Keep-awake:** 10 leases on the controller Sprite during lab work, 10 released, all HTTP 200, none left open.
- **Egress audit:** after running the network probe on the workbench, Fly's audit returned 5 denied
  events (`example.org` ×4, `one.one.one.one` ×1, 03:11:23–03:11:24 IST), status complete.
- **Cleanup:** the workbench and all 10 labs returned 404.
