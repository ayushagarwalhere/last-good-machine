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
There is no score threshold: weak matches still appear as candidates.

## Reproduce

```sh
LGM_CONTROLLER_SPRITE=lgm-controller-... LGM_PINECONE_INDEX=lgm-incidents \
LGM_PINECONE_NAMESPACE=lgm-bench python -m lgm --state .lgm/pc-bench index incident-bench-helper
# ...index the other three, then:
python -m lgm --state .lgm/pc-bench benchmark examples/retrieval-cases.json
```

The seeded records were written straight into a local authority store for the
benchmark; they are fixtures, not real overnight incidents.
