# Project instructions

- Follow the revised brief in `docs/revised-brief.txt` and the scoped requirements
  in `docs/`. The earlier proposal is superseded.
- Do not add `Co-authored-by` trailers or AI co-author attribution to commits.
  Preserve the user's configured Git identity.
- Use short, casual commit messages.
- Follow the build gates in order. Do not invent Sprite CLI syntax or connector
  URLs. Verify platform behavior against official documentation and a real account
  before implementing an adapter around it.
- The user has explicitly authorized implementing the remaining features before
  cloud setup. Local simulations and experimental cloud integrations may be built
  now; live verification remains required before claiming the cloud gates passed.
- Keep check definitions and the durable journal in the controller, outside the
  agent's editable workbench and any restored lab filesystem.
- Never describe fixtures or local simulations as real Sprite, Box, model, or
  overnight-run evidence. Keep planned, observed, reproduced, and verified states
  distinct.
- Preserve Project A's completed source changes when repairing Project B. Verify
  both contracts and the declared repair write-set.
- Keep credentials and generated run evidence out of Git. Use environment-based
  configuration and explicit example files without secret values.
