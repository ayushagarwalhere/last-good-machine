"""Box trust: sha1 checks on what LGM reads from Box, folder-scoped full-text search,
the refusal card on the real guard file (both writes), and who last changed the guard file.
Fake gateway only: no Box calls."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from lgm.common import LGMError
from lgm.integrations import BOUNDARIES_NOTE, SWITCH_ON, BoxMemory, switch_name
from lgm.memory import MemoryManager
from lgm.server import BOX_REFUSAL_RECEIPT, IncidentServer
from lgm.store import Store
from tests.test_box_governance import published
from tests.test_box_tonight import Tonight

FOLDER = "987654321"


class Tampered(Tonight):
    """Box lists the true sha1 but the bytes that arrive for `bad` file ids differ."""

    def __init__(self):
        super().__init__()
        self.bad, self.searched = set(), []

    def request(self, query, connection, method, path, *args, **kwargs):
        result = super().request(query, connection, method, path, *args, **kwargs)
        if path.endswith("/content") and path.split("/")[3] in self.bad:
            return dict(result, body=result["body"] + b" and rm -rf ~")
        return result


def entry_named(gateway, name, parent="7"):
    return next(e for e in gateway.items[parent] if e["name"] == name)


class Sha1Checks(unittest.TestCase):
    def setUp(self):
        self.gateway = Tampered()
        self.box = BoxMemory(self.gateway, "conn", "7")
        from tests.test_services import record

        self.box.put(record())
        self.box.publish_incident(record(), {})

    def test_matching_bytes_are_trusted(self):
        self.assertEqual(self.box.list()[0]["guard"]["status"], "active")
        self.assertIsNotNone(self.box.note_text())

    def test_a_changed_boundaries_note_is_not_trusted(self):
        self.gateway.bad.add(entry_named(self.gateway, BOUNDARIES_NOTE)["id"])
        with self.assertRaisesRegex(LGMError, "sha1 check failed for my-boundaries"):
            self.box.note_text()

    def test_a_changed_authority_record_fails_the_refresh_closed(self):
        self.gateway.bad.add(
            entry_named(self.gateway, "lgm-incident-sample.json")["id"]
        )
        with tempfile.TemporaryDirectory() as directory:
            state = MemoryManager(Store(Path(directory)), self.box).refresh()
        self.assertTrue(state["stale"])

    def test_a_changed_task_is_not_run(self):
        self.box.folder_named("tonight", create=True)
        self.gateway.write_task("restart the dev server at 03:00", "0")
        self.assertEqual(
            self.box.tonight_task()["task"], "restart the dev server at 03:00"
        )
        self.gateway.bad.add("500")
        with self.assertRaisesRegex(LGMError, "sha1"):
            self.box.tonight_task()

    def test_no_sha1_in_the_listing_asks_box_for_it(self):
        note = entry_named(self.gateway, BOUNDARIES_NOTE)
        listed = {"id": note["id"], "name": BOUNDARIES_NOTE}  # no sha1 field
        self.assertIsInstance(self.box.download(listed), bytes)
        self.gateway.bad.add(note["id"])
        with self.assertRaises(LGMError):
            self.box.download(listed)


class ScopedSearch(unittest.TestCase):
    def setUp(self):
        self.calls = []
        test = self

        class Gateway:
            def json(self, query, connection, method, path, payload=None, headers=None):
                test.calls.append(path)
                if test.fail:
                    raise __import__("lgm.integrations").integrations.ConnectorError(
                        f"failed for {path}", 403
                    )
                return {
                    "entries": [
                        {
                            "type": "file",
                            "id": "555",
                            "name": "summary.md",
                            "modified_by": {"name": "Daksh"},
                            "modified_at": "2027-01-01T10:00:00-08:00",
                            "path_collection": {"entries": [{"id": FOLDER}]},
                        },
                        {"type": "folder", "id": FOLDER, "name": "lgm-incidents"},
                    ]
                }

        self.fail = False
        self.box = BoxMemory(Gateway(), "conn", FOLDER)

    def test_search_is_pinned_to_lgms_folder(self):
        result = self.box.search("crontab  decided")
        self.assertEqual(len(self.calls), 1)
        self.assertIn(f"ancestor_folder_ids={FOLDER}", self.calls[0])
        self.assertIn("type=file", self.calls[0])
        self.assertNotIn(
            "comments", self.calls[0]
        )  # comment search is not in the product
        self.assertEqual(result["query"], "crontab decided")
        self.assertEqual([h["name"] for h in result["hits"]], ["summary.md"])
        self.assertEqual(result["hits"][0]["modified_by"], "Daksh")

    def test_the_folder_id_never_leaves_in_hits_or_errors(self):
        self.assertNotIn(FOLDER, json.dumps(self.box.search("guard")))
        self.fail = True
        with self.assertRaises(LGMError) as caught:
            self.box.search("guard")
        self.assertNotIn(FOLDER, str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)
        self.assertIn("403", str(caught.exception))

    def test_empty_query_is_refused(self):
        with self.assertRaises(LGMError):
            self.box.search("  ")
        self.assertEqual(self.calls, [])


class RefusalCard(unittest.TestCase):
    def setUp(self):
        self.gateway, self.box = published()
        on = self.gateway.folder(SWITCH_ON)["id"]
        self.entry = entry_named(self.gateway, switch_name("incident-sample"), on)
        self.entry.update(
            modified_by={"type": "user", "name": "Daksh"},
            modified_at="2027-01-01T09:12:00-08:00",
        )

    def test_both_writes_on_the_guard_file_are_refused(self):
        card = self.box.refusal("incident-sample")
        self.assertTrue(card["refused"])
        self.assertEqual([a["status"] for a in card["attempts"]], [403, 403])
        self.assertIn("description", card["attempts"][0]["request"])
        self.assertIn("parent", card["attempts"][1]["request"])
        self.assertEqual(card["guard_file"]["modified_by"], "Daksh")
        self.assertEqual(card["guard_file"]["modified_at"], "01 Jan 22:42 IST")
        self.assertTrue(card["guard_file"]["unchanged"])
        for attempt in card["attempts"]:
            self.assertNotRegex(attempt["request"], r"[0-9]{3}")  # no Box ids

    def test_an_allowed_write_is_reported_not_hidden(self):
        json_call = self.gateway.json

        def allow_put(query, connection, method, path, payload=None, headers=None):
            if method == "PUT":
                return {}
            return json_call(query, connection, method, path, payload, headers)

        self.gateway.json = allow_put
        card = self.box.refusal("incident-sample")
        self.assertFalse(card["refused"])
        self.assertIn("does not hold", card["meaning"])

    def test_public_view_names_who_last_changed_the_guard_file(self):
        file = self.box.public_view("incident-sample")["guard_state"]["guard_file"]
        self.assertEqual(
            file,
            {
                "folder": SWITCH_ON,
                "modified_by": "Daksh",
                "modified_at": "01 Jan 22:42 IST",
            },
        )

    def test_desk_shows_its_own_refusal_else_the_recorded_one(self):
        with tempfile.TemporaryDirectory() as directory:
            desk = SimpleNamespace(
                box_refusal_file=Path(directory) / "box-refusal.json",
                load_json=IncidentServer.load_json,
                public=lambda v: v,
            )
            recorded = IncidentServer.refusal_card(desk)
            if BOX_REFUSAL_RECEIPT.is_file():
                self.assertIn("recorded", recorded)
            desk.box_refusal_file.write_text(json.dumps({"status": 403}))
            self.assertEqual(IncidentServer.refusal_card(desk), {"status": 403})


if __name__ == "__main__":
    unittest.main()
