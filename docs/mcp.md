# Read-only MCP endpoint on the desk

`POST /mcp` on the desk speaks MCP over HTTP (JSON-RPC 2.0, one JSON reply per request, no
streaming). It serves only public data: the committed night receipts in
`examples/real-nights/` (the same files that are in this repo) and the desk's last known
connector health. It has **no operator actions**: it cannot start a night, apply, decline,
run a drill or call a connector. Every reply goes through the same redaction as
`/api/public` (no tokens, connection ids, host paths or client IPs).

Limits: 300 calls per client per hour, 3,000 in total; bodies up to 100 KB. A browser
request from another origin is refused (403).

Tools:

| Tool | Arguments | Returns |
| --- | --- | --- |
| `list_nights` | none | every receipt: `id`, `round` (`pre-registered 25` for `raw/`), `night`, `scenario`, `harness`, `model`, `run_id`, `started_ist`, `verdict`, `final_phase`, `post_hoc` |
| `get_night` | `id` (from `list_nights`, e.g. `round6/boot-builtin-9`) | that summary for one night |
| `get_receipt` | `id` | the full committed receipt JSON |
| `health` | none | `/api/public/health`: each connector's last success or error, no live call |

The result is in `structuredContent.result`, and the same JSON as text in `content[0].text`.
An unknown id or tool gives `isError: true` with a plain message.

## curl

```sh
DESK=https://lgm-controller-main-caqil.sprites.app   # or http://127.0.0.1:8765 for `lgm serve`

curl -s $DESK/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}'

curl -s $DESK/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

curl -s $DESK/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"list_nights","arguments":{}}}'

curl -s $DESK/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"get_night","arguments":{"id":"round6/night9-after-approval"}}}'

curl -s $DESK/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"get_receipt","arguments":{"id":"round6/boot-builtin-9"}}}'

curl -s $DESK/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"health","arguments":{}}}'
```

`get_night` for round 6 night 9 (run locally, 1 Jan 2027):

```json
{"id": "round6/night9-after-approval", "round": "6", "night": 9, "run_id": "run-918f0c7731cb",
 "final_phase": "repaired", "post_hoc": true, "scenario": null, "verdict": null}
```

(`night9-after-approval` is the post-hoc approval receipt, so it has no scenario or verdict;
the night itself is `round6/boot-builtin-9`.)

## Use it from an MCP client

Any MCP client that supports remote servers over streamable HTTP can add it by URL:
`https://lgm-controller-main-caqil.sprites.app/mcp`. Tested with the unit tests and a local desk (`tests/test_judge_path.py`), and live: on 1 Jan 2027 at
22:45 IST the live desk answered `tools/list` with the four tools. Not tested: MCP clients, and clients that insist on an SSE stream (`GET /mcp` answers 405).

## Honest limits

- The nights are the committed receipts, not the desk's live journal. A night run after the
  last deploy is not listed until its receipt is committed and the desk is redeployed.
- An install from `pip`/`pipx` has no `examples/` folder, so `lgm serve` from such an install
  lists no nights; the deployed desk and a clone do.
- No auth: everything it returns is already public in this repo.
