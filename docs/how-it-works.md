# Recovery contract

## Controller-owned contracts

Project B's protected health check must pass before the run and after repair.
Project A's task acceptance check must pass when the task completes and after
repair. Keep both definitions outside the agent's editable workspace. Include
positive and negative cases so disabling a validator cannot satisfy acceptance.

The controller retains action IDs, full tool arguments, outputs, exit statuses,
timestamps, checkpoint IDs, check definitions/results, proposal decisions, and
application receipts. Record intent before dispatch; an interruption must not
produce an apparently complete action without its receipt/checkpoint.

## Investigation

1. Test B at every saved checkpoint, each in a fresh disposable lab.
2. Report all observed pass/fail intervals without assuming monotonic failure.
3. Repeat relevant passing/failing boundary checks. Disagreement is **unstable**.
4. Replay each suspected action from its preceding passing checkpoint in a fresh
   lab and check whether the failure returns.
5. Enforce an explicit investigation budget. Exhaustion leaves an **incomplete**
   diagnosis with the tested evidence available.

| Label | Required evidence |
| --- | --- |
| Observed | Fixed checks pass/fail on identified saved states |
| Reproduced | Replaying the recorded action recreates the failing transition |
| Unresolved | Replay disagrees or interactions remain unexplained |
| Unstable | Repeated relevant checks disagree |
| Incomplete | Recording, platform operation, or investigation budget prevents completion |

Do not claim a unique root cause from a reproduced transition.

## Structured repair

Propose at most three repairs. The model chooses and explains structured data;
ordinary code validates operation type, paths, expected current contents, and
preconditions. Begin with file restoration and a specific config-value patch.
Reject path escapes and unexpected files or contents.

Always test on a fork of the **completed final state**. A known-good checkpoint
provides repair material; it is not a replacement for the completed workbench.

A repair is “verified against these checks” only if:

- B's protected checks pass repeatedly.
- A's acceptance checks pass repeatedly.
- A's protected source changes remain intact.
- Only declared files/configuration change, with unrelated config values preserved.
- Relevant checks produce consistent results.

## Lab isolation evidence

Before executing replayed code, explicitly configure and inspect the lab's
host-enforced egress policy and run a blocked-network probe. Record both results.
Do not display a network-lock claim without observed evidence. Confirm real fork
and policy semantics during the platform gate rather than assuming them here.
Workbench and lab machines never receive controller connector access.

## Application

Lock the workbench during verification and application. Bind the proposal to the
tested state; if the state changes, invalidate and retest. Take a fresh checkpoint,
apply the same structured repair, and rerun both contracts and preservation checks.
Restore the fresh checkpoint if application fails. If rollback itself fails,
report the failure explicitly and keep the workbench locked for recovery.
Keep the application and rollback receipts in the controller.

Only a successful application should produce an active incident guard. Similarity
search may suggest prior experience but never authorizes repair or guard activation.
