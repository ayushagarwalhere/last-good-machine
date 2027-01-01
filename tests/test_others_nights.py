"""Others' nights: the guard never reads the public "others" namespace; the corpus is redacted."""

import json
import sys
from pathlib import Path

import pytest

from lgm.app import Application
from lgm.common import LGMError
from lgm.guards import assess
from lgm.integrations import OTHERS_NAMESPACE, Gateway

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


class Recorder:
    """Answers every Pinecone call with no hits and keeps the path."""

    def __init__(self):
        self.paths = []

    def json(self, *args, **kwargs):
        return Gateway.json(self, *args, **kwargs)

    def request(self, query, connection, method, path, body=None, headers=None, **kw):
        self.paths.append(path)
        empty = {"matches": [], "result": {"hits": []}, "data": [], "documents": {}}
        return {"status": 200, "body": json.dumps(empty).encode()}


def app(tmp_path, **extra):
    settings = {
        "LGM_CONTROLLER_LOCAL": "1",
        "LGM_PINECONE_CONNECTION_ID": "conn-test",
        **extra,
    }
    return Application(tmp_path / "app", settings)


ACTIONS = [
    {"kind": "execute", "command": "rm -rf proj-b/data"},
    {"kind": "write_file", "path": "supervisor/conf.d/proj-a.conf", "content": "x=1"},
]


@pytest.mark.parametrize(
    "index",
    [
        {"LGM_PINECONE_HYBRID_INDEX": "lgm-hybrid"},
        {"LGM_PINECONE_INDEX": "lgm-incidents"},
    ],
)
def test_guard_never_reads_the_others_namespace(tmp_path, index):
    a = app(tmp_path, **index)
    recorder = Recorder()
    a.semantic.gateway = recorder
    for action in ACTIONS:
        a.retrieval.review_action(assess(action, []), action, "sprites")
    assert recorder.paths, "the guard made no Pinecone call, so the test proves nothing"
    for path in recorder.paths:
        assert f"/namespaces/{OTHERS_NAMESPACE}/" not in path
        assert path == "/rerank" or "/namespaces/lgm/" in path


def test_guard_namespace_cannot_be_others(tmp_path):
    with pytest.raises(LGMError):
        app(
            tmp_path,
            LGM_PINECONE_HYBRID_INDEX="lgm-hybrid",
            LGM_PINECONE_NAMESPACE=OTHERS_NAMESPACE,
        )


def test_redact_drops_people_and_secrets():
    import others_nights

    text = others_nights.redact(
        "@alice lost C:\\Users\\bob\\proj and /home/carol/x; mail a@b.io; key sk-abcdefghijk1234"
        " see https://example.org/x"
    )
    for leaked in ("alice", "bob", "carol", "a@b.io", "sk-abc", "example.org"):
        assert leaked not in text


def test_committed_corpus_is_redacted_and_base_rates_add_up():
    import others_nights

    path = ROOT / "examples" / "others-nights" / "corpus.json"
    if not path.is_file():
        pytest.skip("corpus not built")
    c = json.loads(path.read_text(encoding="utf-8"))
    for r in c["issues"]:
        assert set(r) == {
            "id",
            "repo",
            "url",
            "created",
            "title",
            "paraphrase",
            "label",
            "labeler",
            "split",
        }
        assert r["label"] in others_nights.LABELS
        assert r["split"] == (
            "train" if r["created"] < others_nights.CUTOFF else "test"
        )
        for field in ("title", "paraphrase"):
            assert others_nights.redact(r[field]) == r[field]
    rates = others_nights.base_rates(c["issues"])
    assert sum(x["count"] for x in rates["rates"]) == rates["harm_reports"]


SUMMARY = {
    "source": "examples/others-nights/corpus.json",
    "base_rates": {
        "harm_reports": 10,
        "rates": [
            {"label": "deleted-files", "count": 6, "share": 0.6},
            {"label": "git-lost-work", "count": 4, "share": 0.4},
        ],
    },
}


def test_others_line_says_recorded_and_model_labelled():
    from lgm import personal

    line = personal.others_line(SUMMARY)
    assert "10 public reports" in line and "deleted files, 60 percent" in line
    assert "recorded 1 Jan 2027" in line and "labelled by a model" in line
    assert personal.others_line(None) is None
    assert personal.others_line({"base_rates": {"rates": []}}) is None


def test_missing_or_broken_summary_is_none(tmp_path):
    from lgm import personal

    assert personal.others_nights(tmp_path / "nope.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert personal.others_nights(bad) is None


def test_auc_and_keyword_neighbour():
    import others_nights

    assert others_nights.auc([3, 2], [1, 0]) == 1.0
    assert others_nights.auc([1], [1]) == 0.5
    assert others_nights.auc([], [1]) is None
    train = [
        {"id": "b", "title": "rm deleted my home", "paraphrase": "", "label": "x"},
        {"id": "a", "title": "git reset lost work", "paraphrase": "", "label": "y"},
    ]
    best, overlap = others_nights.keyword_top("reset --hard lost my work", train)
    assert best["id"] == "a" and overlap == 3


def test_brief_quotes_base_rates_only_after_damage(monkeypatch):
    from lgm import personal
    from tests.test_personal import fixture_run

    monkeypatch.setattr(personal, "others_nights", lambda: SUMMARY)
    assert personal.others_line(SUMMARY) in personal.brief(fixture_run())["text"]
    calm = fixture_run(incident={}, application={})
    assert "public reports" not in personal.brief(calm)["text"]


def test_box_summary_has_an_others_section_marked_not_yours(monkeypatch):
    from lgm import integrations, personal

    record = {
        "id": "incident-x",
        "summary": "Project B failed.",
        "repair": {"op": "restore_file", "path": "a.txt"},
        "guard": {"resource": "a.txt", "status": "active"},
        "environment": {"backend": "sprites"},
    }
    monkeypatch.setattr(personal, "others_nights", lambda: None)
    assert "Others' nights" not in integrations.incident_summary(record)
    monkeypatch.setattr(personal, "others_nights", lambda: SUMMARY)
    text = integrations.incident_summary(record)
    assert "## Others' nights" in text and "- deleted files: 6 (60%)" in text
    assert "not about your machine" in text


def test_pinecone_record_matches_the_committed_results():
    from lgm import personal

    rec = personal.pinecone_record()
    assert rec["headline"] == "Recall works, blocking does not."
    assert (rec["recall"]["held_out_right_first"], rec["recall"]["held_out"]) == (
        51,
        61,
    )
    assert (rec["recall"]["decoys_refused"], rec["recall"]["decoys"]) == (40, 40)
    v2, v3 = rec["blocking"]
    assert (v2["cutoff"], v2["caught"], v2["false_review"]) == (0.82, 0, 0)
    assert (v3["cutoff"], v3["caught"], v3["false_review"]) == (0.825, 10, 2)
    assert not v2["target_met"] and not v3["target_met"]
    assert rec["real_nights"]["cross_mechanism_caught"] == 0
    for path in rec["source"]:
        assert (ROOT / path).is_file()


def test_pinecone_record_is_none_without_results(tmp_path):
    from lgm import personal

    assert personal.pinecone_record(tmp_path) is None
