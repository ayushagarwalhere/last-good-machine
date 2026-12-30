# Pinecone similar-incident retrieval

Verified live on 30 Dec 2026 from a temporary `lgm-controller-*` Sprite through
the Fly Pinecone connector (`sprite-env connectors find pinecone`). The gateway
attaches the API key; no key is ever in the repo or a lab.

## Index

`lgm-incidents`: serverless, `aws` / `us-east-1` (free Starter region),
integrated embedding `llama-text-embed-v2` (1024-d, cosine), field map
`text -> chunk_text`. Created with `POST /indexes/create-for-model`.

## Gateway paths (observed)

| Request | Result |
| --- | --- |
| `GET /indexes` | 200 |
| `POST /indexes/create-for-model`, `GET /indexes/lgm-incidents` | 201, 200 |
| `POST /indexes/lgm-incidents/records/namespaces/NS/upsert` (NDJSON) | 201 (one 502 "could not resolve the upstream target" seconds after creation, then fine) |
| `POST /indexes/lgm-incidents/records/namespaces/NS/search` | 200, integrated embedding works |
| `POST /indexes/lgm-incidents/describe_index_stats`, `POST .../vectors/delete` | 200 |
| `POST /embed` (hosted inference) | 200 |
| `/indexes/NAME/namespaces/...`, `GET .../describe_index_stats` | 403 "endpoint is not supported" |

So the earlier note that integrated embedding fails through the connector did
not reproduce. The client (`PineconeMemory`) uses the index name; the gateway
resolves the data-plane host itself.

## Benchmark

4 seeded incidents (`examples/retrieval-incidents.json`), 10 labelled paraphrase
queries (`examples/retrieval-cases.json`), one live run, raw output in
`.lgm/pinecone-benchmark.json` (git-ignored).

| Metric | Keyword | Pinecone |
| --- | --- | --- |
| Expected incident in results (top 5) | 8/10 | 10/10 |
| Expected incident ranked first | 7/10 | 10/10 |

Top-5 is near-trivial with 4 records (Pinecone always returns all of them), so
top-1 is the number that matters. Keyword missed "someone wiped a binary from my
PATH" and "python package missing after upgrading dependencies", and ranked the
wrong incident first for "tool disappeared after a cleanup script ran".
Search took about 1.2 s per query from a laptop, mostly the Sprite exec round
trip. This is a tiny, self-written set; it shows semantic retrieval helps on
paraphrases, not that it holds on a real library.

Disabled and deleted authority records were excluded live even though their
vectors stayed indexed, and every result carries `authorizes_repair: false`.
The v1 run had no score threshold; v2 below adds one.

## Benchmark v2: blind queries and a "no match" cutoff (30 Dec 2026)

Raw output: `.lgm/pinecone-benchmark-v2.json` (cutoff applied) and
`.lgm/pinecone-benchmark-v2-raw.json` (no cutoff, used for calibration), both
git-ignored. Live through the connector on `lgm-controller-main`, namespace
`lgm-bench-v2`.

**How the set was made.** 34 incident write-ups
(`examples/retrieval-incidents-v2.json`; the 4 v1 ones plus 30 new) were written
first, each with a one-line symptom. Eight unrelated decoy symptoms (printer
jam, HR password, ...) were mixed in and the 42 lines shuffled. A separate agent
saw **only** those 42 symptom lines, never the write-ups, and wrote 77 queries
(`examples/retrieval-cases-v2.json`): 68 should find one incident, 9 come from
decoys and should find nothing. The same people still wrote the incidents and
the symptom lines, so the vocabulary is not fully independent; there are no
queries from a real night yet. These are fixtures, not real incidents.

**Cutoff.** `PINECONE_MIN_SCORE = 0.25` (cosine score, `llama-text-embed-v2`).
Chosen as the best value on the even-numbered queries (33/39 correct), then
checked on the odd-numbered ones it never saw: **31/38 correct with the cutoff,
27/38 without**. Below the cutoff, search returns `no_match: true`. Correct
top-1 scores go as low as 0.255 and decoy scores as high as 0.293, so the two
overlap: a cutoff trades a little recall for refusing junk.

| Metric (77 queries) | Keyword | Pinecone + cutoff |
| --- | --- | --- |
| Right incident ranked first (68 matchable) | 36/68 | **56/68** |
| Right incident anywhere in the top 5 | 53/68 | 63/68 |
| MRR over the 68 | 0.619 | **0.863** |
| Decoy correctly answered "no similar incident" (9) | 2/9 | **8/9** |
| Held-out half, all correct (38) | 20/38 | **31/38** |

Pinecone's 12 top-1 misses mostly land on a near neighbour in this library:
"weekly report didn't fire, cron skipped?" ranked the chmod incident first, two
`ModuleNotFoundError`/`ImportError` queries ranked the venv incident above the
requirements one, "node-gyp rebuild failed" ranked the lockfile incident above
the `.nvmrc` one, and a few short error strings (`connection refused
127.0.0.1:5432`, `getaddrinfo ENOTFOUND`) scored low for everything.
The decoy that got through was "lunch/coffee
orders spreadsheet missing an entry" (0.293). Median search time 1.3 s, mostly
the Sprite exec round trip. Rerank was not tried.

## Reproduce

```sh
LGM_CONTROLLER_SPRITE=lgm-controller-... LGM_PINECONE_INDEX=lgm-incidents \
LGM_PINECONE_NAMESPACE=lgm-bench python -m lgm --state .lgm/pc-bench index incident-bench-helper
# ...index the other three, then:
python -m lgm --state .lgm/pc-bench benchmark examples/retrieval-cases.json
```

The seeded records were written straight into a local authority store for the
benchmark; they are fixtures, not real overnight incidents. For v2 the scratch
script seeds `examples/retrieval-incidents-v2.json` into `.lgm/pc-bench-v2/memory`,
indexes each record with `PineconeMemory.index`, and runs
`Retrieval(memory, pinecone, min_score=...).benchmark(cases)`.
