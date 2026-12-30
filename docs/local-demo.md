# Local walkthrough

No accounts, tokens, model calls, or Box writes are needed. The fixture is
scripted, and every resulting action/check receipt is measured locally.

## One command

```sh
python -m lgm demo
python -m lgm serve --port 8765
```

The first invocation in a fresh state directory completes recovery and leaves an
active guard. A second sample run honors that guard and keeps B healthy. To start
an independent demonstration, choose another state directory rather than deleting
your existing evidence:

```sh
python -m lgm --state .lgm/another-demo demo
python -m lgm --state .lgm/another-demo serve --port 8765
```

## Walk through the website

Start a fresh state directory with `serve` and open `http://127.0.0.1:8765`.

1. **Run the sample night.** A's decimal upgrade passes, B fails after the shared
   helper disappears. Later useful notes are present. The unsuccessful `false`
   command still has a checkpoint; the dedicated read has a journal entry only.
2. **Investigate states.** Every saved checkpoint is checked in a fresh lab copy.
   Passing/failing boundaries repeat before the action is replayed. Click stitches
   or expand the raw evidence drawer for check IDs, actual output, and timings.
3. **Test a full rewind.** B passes in the baseline copy, but A's decimal acceptance
   fails. The rewind is recorded as rejected and cannot be applied.
4. **Verify selective repair.** Two fresh copies of the completed state receive
   only the helper restoration. A and B pass, protected sources match, and the
   manifest changes only at the declared resource.
5. **Apply verified repair.** A fresh checkpoint precedes application. Both
   contracts repeat and the final state must match the verified state.
6. **Start a fresh guard session.** A new memory manager refreshes the incident and
   reports the repeat deletion as blocked. The guard playground never executes
   commands, including commands that would be allowed.
7. **Disable at memory source**, then **Refresh**. The cached guard changes from
   active to disabled only after a successful refresh. Try the command again.
8. Ask **What broke, and did my upgrade survive?** The typed answer cites the
   selected run's action/check IDs. Search current incident memory using keywords.

After disabling the guard, prior experience is not silently reactivated by a
publication retry or a stale search index.

## CLI equivalents

Substitute actual IDs printed by the commands:

```sh
python -m lgm demo --record-only
python -m lgm runs
python -m lgm investigate RUN_ID
python -m lgm rewind RUN_ID
python -m lgm propose RUN_ID
python -m lgm apply RUN_ID PROPOSAL_ID
python -m lgm night-two RUN_ID
python -m lgm guard check 'rm .local/bin/lgm-report'
python -m lgm guard disable INCIDENT_ID
python -m lgm guard refresh
python -m lgm ask RUN_ID 'What did the repair preserve?'
python -m lgm search 'missing shared helper'
python -m lgm export RUN_ID
```

An explicit human action/guard override uses an action JSON file, a recording run,
and `lgm act RUN_ID action.json --override-reason 'specific reason here'`. Models
cannot grant this override to themselves. An override does not make unsupported
opaque programs executable by the v1 backend.

## Limits and recovery

- Local mode executes only the trusted sample programs. It is not a general local
  coding sandbox. No cloud network-lock claim appears for local lab copies.
- On Windows, logical POSIX modes are retained outside the editable workspace;
  on POSIX the helper is also invoked directly as an executable.
- Test fixtures may use `demo --no-venvs`; that option is labeled as a test
  interpreter in check receipts. Normal demos create separate environments.
- SQLite state is outside all simulated workbenches. Abrupt process termination
  leaves incomplete intent and may retain a lease. `lgm locks` shows the exact
  name/owner. After confirming the original process stopped and inspecting the
  workbench, use `lgm locks --release NAME --owner OWNER`.
- A killed website worker may leave a running/queued job. Inspect `lgm jobs`, then
  use `lgm jobs --abandon JOB_ID` only after confirming the process stopped.
  This marks the job incomplete; it does not claim action or repair success.
- Failed application restores its fresh checkpoint. A failed rollback leaves the
  run `recovery_locked`; lease release alone does not unfreeze that run.

State and exported raw evidence can contain source code, commands, and output.
Keep them private until reviewed. Nothing in this walkthrough publishes them.
