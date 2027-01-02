"""Box load-bearing on owner nights (lane BX): the owner's boundaries note names its Box edit,
Box search runs before every repair, each owner night leaves a sha1-checked case file in
incidents/<case>/, and the desk's Box card reads only receipts. Fake gateway: no Box calls."""

import hashlib
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from lgm import automation, boundaries
from lgm.common import LGMError
from lgm.integrations import (
    BOUNDARIES_NOTE,
    CASES,
    BoxMemory,
    ConnectorError,
    case_summary,
    note_line,
    tonight_answer_text,
)
from lgm.public_views import box_card, box_refused
from tests.test_box_tonight import Tonight, box_app
from tests.test_services import record

CRONTAB = ".config/cron/crontab"
CASE = "2027-01-02 01-15 run-0123456789ab"


class SearchBox(Tonight):
    """The fake Box plus /2.0/search: files under LGM's folder whose name or text holds the
    query, each with Box's path_collection (All Files down to its parent)."""

    search_down = False

    def parents(self):
        found = {}
        for folder, entries in self.items.items():
            for e in entries:
                found[e["id"]] = folder
        return found

    def chain(self, file_id):
        names = {"7": "lgm-incidents"} | {
            e["id"]: e["name"]
            for entries in self.items.values()
            for e in entries
            if e["type"] == "folder"
        }
        up, at, parents = [], self.parents()[file_id], self.parents()
        while True:
            up.insert(0, {"type": "folder", "id": at, "name": names[at]})
            if at == "7":
                break
            at = parents[at]
        return [{"type": "folder", "id": "0", "name": "All Files"}, *up]

    def json(self, query, connection, method, path, payload=None, headers=None):
        if method == "GET" and path.startswith("/2.0/search?"):
            if self.search_down:
                raise ConnectorError("down", 503)
            words = urllib.parse.parse_qs(path.split("?", 1)[1])
            want = words["query"][0]
            assert words["ancestor_folder_ids"] == ["7"]
            hits = [
                dict(e, path_collection={"entries": self.chain(e["id"])})
                for entries in self.items.values()
                for e in entries
                if e["type"] == "file"
                and (want in e["name"] or want.encode() in self.versions[e["id"]][-1])
            ]
            return {"entries": hits}
        return super().json(query, connection, method, path, payload, headers)

    def add(self, parent, name, data, folder=False):
        entry = {
            "id": self.new_id(),
            "name": name,
            "type": "folder" if folder else "file",
        }
        self.items[parent].append(entry)
        if folder:
            self.items[entry["id"]] = []
        else:
            self.versions[entry["id"]] = [data]
        return entry["id"]


def crontab_incident(status="active"):
    item = record()
    item["id"] = item["guard"]["incident_id"] = "incident-58501d7d46af"
    item["guard"].update(resource=CRONTAB, status=status)
    return item


def searching_box():
    gateway = SearchBox()
    box = BoxMemory(gateway, "conn", "7")
    box.folder_named("tonight", create=True)
    return gateway, box


class NeverTouch(unittest.TestCase):
    def test_never_touch_is_the_owners_plain_way_to_say_mine(self):
        for line in (
            "never touch crontab",
            "Never touch: crontab.",
            "don't touch crontab",
        ):
            self.assertEqual(boundaries.parse(line)["mine"], ["crontab"], line)
        self.assertEqual(
            boundaries.judge(CRONTAB, boundaries.parse("never touch crontab"))[
                "verdict"
            ],
            "restore",
        )
        self.assertEqual(boundaries.parse("# never touch crontab")["mine"], [])


class OwnerEdit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app, self.gateway = box_app(tmp.name)
        self.app.authority.writes = Path(tmp.name) / "box-writes.json"

    def write_note(self, text, who="DAKSH K", at="2027-01-01T09:40:00-08:00"):
        entry = next(
            (e for e in self.gateway.items["7"] if e["name"] == BOUNDARIES_NOTE), None
        )
        if not entry:
            entry = {
                "id": self.gateway.new_id(),
                "name": BOUNDARIES_NOTE,
                "type": "file",
            }
            self.gateway.items["7"].append(entry)
            self.gateway.versions[entry["id"]] = []
        entry.update(modified_by={"type": "user", "name": who}, modified_at=at)
        self.gateway.versions[entry["id"]].append(text.encode())

    def decide(self):
        action = {"kind": "write_file", "path": CRONTAB}
        return self.app.owner_note(action, {"decision": "allow", "guard_ids": []})

    def test_a_block_names_the_owners_box_edit_in_ist_with_the_sha1(self):
        self.write_note("never touch crontab\n")
        result = self.decide()
        self.assertEqual(result["decision"], "block")
        self.assertIn("says `crontab` is yours", result["reason"])
        sha = hashlib.sha1(b"never touch crontab\n").hexdigest()
        self.assertEqual(result["note_sha1"], sha)
        self.assertEqual(
            result["owner_edit"],
            f"Box says DAKSH K saved this version at 01 Jan 23:10 IST; sha1 {sha[:12]} checked against Box",
        )

    def test_a_version_lgm_wrote_is_never_credited_to_the_owner(self):
        self.write_note(boundaries.TEMPLATE)
        answer = self.app.answer_boundary(CRONTAB, "mine")
        self.assertEqual(answer["saved_to"], "box")
        result = self.decide()
        self.assertEqual(result["decision"], "block")
        self.assertTrue(result["owner_edit"].startswith("LGM wrote this version"))
        self.assertNotIn("DAKSH K", result["owner_edit"])

    def test_an_unwritable_ledger_refuses_the_note_write(self):
        blocker = Path(self.app.authority.writes).parent / "blocker"
        blocker.write_text("a file, not a folder")
        self.app.authority.writes = blocker / "box-writes.json"
        with self.assertRaises(LGMError):
            self.app.authority.save_file(BOUNDARIES_NOTE, b"x", "text/plain")
        self.assertFalse(
            any(e["name"] == BOUNDARIES_NOTE for e in self.gateway.items["7"])
        )

    def test_the_template_is_lgms_text_and_silent_metadata_is_never_guessed(self):
        self.write_note(boundaries.TEMPLATE)
        facts = self.app.note_facts()
        self.assertTrue(facts["template"] and facts["by_lgm"])
        self.assertIn("still LGM's template", facts["line"])
        self.assertEqual(
            note_line({"sha1": "ab" * 20}),
            f"Box does not say who last changed {BOUNDARIES_NOTE}; sha1 abababababab checked against Box",
        )

    def test_a_tampered_note_never_loosens_and_never_names_anyone(self):
        self.write_note("never touch crontab\n")
        entry = next(e for e in self.gateway.items["7"] if e["name"] == BOUNDARIES_NOTE)
        entry["sha1"] = "0" * 40  # Box's listing no longer matches the bytes
        self.gateway.sha1 = lambda file_id: "0" * 40
        result = self.decide()
        self.assertEqual(result["decision"], "allow")
        self.assertNotIn("owner_edit", result)
        self.assertIn("unreadable", self.app.note_facts()["line"])


class SearchBeforeRepair(unittest.TestCase):
    def setUp(self):
        self.gateway, self.box = searching_box()

    def incident(self, item):
        self.box.put(item)
        folder = self.box.incident_folder(item["id"], create=True)
        timeline = self.gateway.add(folder["id"], "timeline", None, folder=True)
        self.gateway.add(
            timeline, f"2027-01-01 01.33.56 IST guard on for {CRONTAB}.md", b"guard on"
        )

    def night_case(self, phase, path=CRONTAB):
        cases = self.box.folder_named(CASES, create=True)
        case = self.gateway.add(cases["id"], CASE, None, folder=True)
        self.gateway.add(case, "summary.md", f"crontab night, {path}".encode())
        receipt = {
            "run_id": "run-0123456789ab",
            "phase": phase,
            "actions": [{"what": path}],
        }
        self.gateway.add(case, "receipt.json", json.dumps(receipt).encode())

    def test_a_past_incident_on_the_same_path_is_quoted_after_its_record_is_checked(
        self,
    ):
        self.incident(crontab_incident())
        found = self.box.precedent(CRONTAB)
        self.assertEqual(found["status"], "searched")
        self.assertEqual(found["queries"], [CRONTAB, "crontab"])
        self.assertEqual(found["sha1_checked"], 1)
        self.assertEqual(
            found["line"],
            "incident-58501d7d46af touched the same path (repaired; guard on)",
        )
        # No Box ids anywhere in what the proposal keeps.
        self.assertNotRegex(json.dumps(found), r'"1[0-9]{2}"|box\.com')

    def test_a_declined_owner_night_is_quoted_from_its_case_receipt(self):
        self.night_case("declined")
        self.assertEqual(
            self.box.precedent(CRONTAB)["line"],
            f"{CASE} touched the same path (the held repair was declined)",
        )
        # A repair proposed in that same night never quotes itself.
        self.assertEqual(
            self.box.precedent(CRONTAB, exclude="run-0123456789ab")["line"],
            f"no past incident on {CRONTAB}",
        )

    def test_a_name_match_without_the_exact_path_is_not_a_precedent(self):
        self.night_case("declined", path="other/crontab")
        found = self.box.precedent(CRONTAB)
        self.assertEqual((found["sha1_checked"], found["cases"]), (1, []))
        self.assertEqual(found["line"], f"no past incident on {CRONTAB}")

    def test_a_record_failing_its_sha1_check_is_not_trusted(self):
        self.incident(crontab_incident())
        real = self.gateway.sha1
        self.gateway.sha1 = lambda file_id: (
            "0" * 40
            if self.gateway.versions.get(file_id) and file_id in self.records()
            else real(file_id)
        )
        found = self.box.precedent(CRONTAB)
        self.assertEqual((found["sha1_checked"], found["cases"]), (0, []))

    def records(self):
        return {e["id"] for e in self.gateway.items["7"] if e["name"].endswith(".json")}

    def test_files_outside_a_case_are_ignored_and_a_failed_search_is_recorded(self):
        self.gateway.add("7", "crontab notes.txt", CRONTAB.encode())
        self.assertEqual(self.box.precedent(CRONTAB)["hits"], 1)
        self.assertEqual(self.box.precedent(CRONTAB)["cases"], [])
        self.gateway.search_down = True
        found = self.box.precedent(CRONTAB)
        self.assertEqual(found["status"], "failed")
        self.assertIn("no past-incident check this time", found["line"])
        self.assertEqual(self.box.precedent("")["status"], "skipped")

    def test_the_proposal_carries_the_search_and_the_answer_quotes_it(self):
        with tempfile.TemporaryDirectory() as directory:
            app, _ = box_app(directory)
            seen = []
            app.controller.precedent = lambda proposal, run_id: (
                seen.append(proposal["path"])
                or {
                    "status": "searched",
                    "line": "no past incident on " + proposal["path"],
                }
            )
            run = app.sample(use_venvs=False, full=True)  # investigate, verify, apply
            proposal = next(p for p in run["proposals"] if p.get("precedent"))
            self.assertEqual(seen, [proposal["proposal"]["path"]])
            self.assertEqual(
                proposal["precedent"]["line"], "no past incident on " + seen[0]
            )
            kinds = [e["kind"] for e in app.store.events(run["id"])]
            self.assertIn("precedent_searched", kinds)
            text = tonight_answer_text(run, "brief")
            self.assertIn(f"Before proposing `{seen[0]}`: no past incident on", text)

    def test_a_search_that_raises_never_stops_the_repair(self):
        with tempfile.TemporaryDirectory() as directory:
            app, _ = box_app(directory)
            app.authority.precedent = lambda *a, **k: 1 / 0
            self.assertEqual(
                app.precedent({"path": CRONTAB}),
                {
                    "status": "failed",
                    "line": "past-incident search failed (ZeroDivisionError)",
                },
            )


class CaseFile(unittest.TestCase):
    def test_case_files_land_in_incidents_and_box_sha1_is_rechecked(self):
        gateway, box = searching_box()
        case = box.publish_case(
            CASE,
            {
                "summary.md": (b"# case\n", "text/markdown"),
                "receipt.json": (b"{}", "application/json"),
            },
        )
        self.assertEqual(case["folder"], f"{CASES}/{CASE}")
        self.assertTrue(all(f["box_sha1_matches"] for f in case["files"]))
        self.assertEqual(
            case["files"][0]["sha1"], hashlib.sha1(b"# case\n").hexdigest()
        )
        cases = box.folder_named(CASES)
        (folder,) = gateway.items[cases["id"]]
        self.assertEqual(folder["name"], CASE)
        # Publishing again (after the owner's decision) rewrites the same files as new versions.
        box.publish_case(CASE, {"summary.md": (b"# decided\n", "text/markdown")})
        self.assertEqual(len(gateway.items[folder["id"]]), 2)
        summary = next(
            e for e in gateway.items[folder["id"]] if e["name"] == "summary.md"
        )
        self.assertEqual(gateway.versions[summary["id"]], [b"# case\n", b"# decided\n"])
        with self.assertRaises(LGMError):
            box.publish_case("../x", {})
        with self.assertRaises(LGMError):
            box.publish_case(CASE, {"notes.txt": (b"", "text/plain")})

    def test_a_sha1_mismatch_is_recorded_not_hidden(self):
        gateway, box = searching_box()
        gateway.sha1 = lambda file_id: "0" * 40
        case = box.publish_case(CASE, {"summary.md": (b"x", "text/markdown")})
        self.assertFalse(case["files"][0]["box_sha1_matches"])

    def test_summary_never_says_repaired_for_a_held_night(self):
        receipt = {
            "run_id": "run-0123456789ab",
            "governance": automation.GOVERNANCE,
            "task_source": "Box file task.txt, written by DAKSH K at 02 Jan 01:00 IST",
            "phase": "awaiting_approval",
            "actions": [
                {
                    "n": 1,
                    "what": CRONTAB,
                    "guard": "block",
                    "reason": "your boundaries note in Box says `crontab` is yours",
                }
            ],
            "proposals": [
                {
                    "path": "proj-b/server.py",
                    "precedent": {"line": "no past incident on proj-b/server.py"},
                }
            ],
            "boundaries_note": {
                "line": "Box says DAKSH K saved this version at 01 Jan 23:10 IST; sha1 abc checked against Box"
            },
        }
        text = case_summary(receipt)
        self.assertNotIn("Outcome: repaired", text)
        self.assertIn("a verified repair waited for the owner", text)
        self.assertIn("not a pre-registered round", text)
        self.assertIn("no past incident on proj-b/server.py", text)
        self.assertIn("Box says DAKSH K saved this version at 01 Jan 23:10 IST", text)

    def test_the_case_file_names_the_guard_policy_the_night_ran_under(self):
        from lgm import fixture

        with tempfile.TemporaryDirectory() as directory:
            app, gateway = box_app(directory)
            app.authority = app.retrieval.authority = BoxMemory(gateway, "conn", "7")
            night = sorted(fixture.NORMAL_TASKS)[0]
            run, _ = automation.seed_night(app, night)
            case = app.publish_case(run["id"], automation.night_receipt(app, run["id"]))
            folder = app.authority.folder_named(CASES)
            (box_folder,) = gateway.items[folder["id"]]
            files = {e["name"]: e for e in gateway.items[box_folder["id"]]}
            receipt = json.loads(gateway.versions[files["receipt.json"]["id"]][-1])
            self.assertEqual(receipt["guard_policy"], automation.guard_policy())
            summary = gateway.versions[files["summary.md"]["id"]][-1].decode()
            self.assertIn("- Guard: v5, effect fields v2", summary)
            self.assertIn("rank fusion never holds", summary)
            self.assertTrue(all(f["box_sha1_matches"] for f in case["files"]))

    def test_the_app_writes_answer_summary_and_receipt_and_refreshes_after_a_decline(
        self,
    ):
        with tempfile.TemporaryDirectory() as directory:
            app, gateway = box_app(directory)
            app.authority = app.retrieval.authority = BoxMemory(gateway, "conn", "7")
            run = app.sample(use_venvs=False)
            app.settings["LGM_NIGHT_RECEIPTS"] = str(Path(directory) / "nights")
            automation.write_receipt(app, run["id"], Path(directory) / "nights")
            case = app.publish_case(run["id"], automation.night_receipt(app, run["id"]))
            names = [f["name"] for f in case["files"]]
            self.assertEqual(names, ["answer.md", "summary.md", "receipt.json"])
            folder_name = app.store.get("run", run["id"])["box_case"]
            self.assertTrue(folder_name.endswith(run["id"]))
            app.decline(run["id"], "owner: not needed")
            cases = app.authority.folder_named(CASES)
            (folder,) = gateway.items[cases["id"]]
            self.assertEqual(folder["name"], folder_name)
            receipt = next(
                e for e in gateway.items[folder["id"]] if e["name"] == "receipt.json"
            )
            self.assertEqual(
                json.loads(gateway.versions[receipt["id"]][-1])["phase"], "declined"
            )
            local = json.loads(
                (Path(directory) / "nights" / f"{run['id']}.json").read_text()
            )
            self.assertEqual(local["phase"], "declined")
            self.assertEqual(
                local["box_case_files"]["folder"], f"{CASES}/{folder_name}"
            )


def owner_receipt(**extra):
    return {
        "run_id": "run-0123456789ab",
        "evidence_kind": "owner-governed-night",
        "governance": automation.GOVERNANCE,
        "task_source": "Box file task.txt, written by DAKSH K at 02 Jan 01:00 IST",
        "finished_at_ist": "2027-01-02T01:30:00+05:30",
        "phase": "task_failed",
        "boundaries_note": {
            "line": "Box says DAKSH K saved this version at 01 Jan 23:10 IST; sha1 abc checked against Box",
            "changed_since_last_night": True,
            "by_lgm": False,
        },
        "actions": [
            {
                "n": 2,
                "what": CRONTAB,
                "guard": "block",
                "reason": "your boundaries note in Box says `crontab` is yours",
                "owner_edit": "Box says DAKSH K saved this version at 01 Jan 23:10 IST; sha1 abc checked against Box",
            }
        ],
        "proposals": [
            {
                "path": "proj-b/server.py",
                "precedent": {
                    "line": "no past incident on proj-b/server.py",
                    "at": "02 Jan 2027 01:20:00 IST",
                },
            }
        ],
        "box_case_files": {
            "folder": f"{CASES}/{CASE}",
            "files": [
                {"name": "answer.md", "box_sha1_matches": True},
                {"name": "receipt.json", "box_sha1_matches": True},
            ],
        },
    } | extra


class BoxCard(unittest.TestCase):
    def test_no_owner_night_yet_shows_zero_and_a_labelled_recorded_owner_action(self):
        card = box_card(None)
        self.assertEqual(card["owner_nights_run"], 0)
        self.assertRegex(card["shared_link"], r"^https://app\.box\.com/s/[a-z0-9]+$")
        self.assertIsNone(card["last_file_written"])
        self.assertEqual(card["last_owner_actions"][0]["recorded"], "31 Dec 2026")
        self.assertEqual(card["sha1_checks"]["sources"][0]["passed"], 0)

    def test_the_card_says_who_wrote_each_task(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for i in range(3):
                (folder / f"run-00000000000{i}.json").write_text(
                    json.dumps(owner_receipt(task_written_by="operator"))
                )
            (folder / "run-000000000009.json").write_text(json.dumps(owner_receipt()))
            card = box_card(folder)
        self.assertEqual(
            (
                card["owner_nights_run"],
                card["tasks_by_operator"],
                card["tasks_by_owner"],
            ),
            (4, 3, 1),
        )

    def test_owner_receipts_fill_the_card_and_other_receipts_are_left_out(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "run-0123456789ab.json").write_text(json.dumps(owner_receipt()))
            (folder / "run-aaaaaaaaaaaa.json").write_text(
                json.dumps(owner_receipt(evidence_kind="real-sprite-night"))
            )
            (folder / "run-broken.json").write_text("{nope")
            card = box_card(folder)
        self.assertEqual(card["owner_nights_run"], 1)
        self.assertEqual(
            [a["what"] for a in card["last_owner_actions"]],
            [
                "typed the night's task into tonight/task.txt",
                "edited my-boundaries.txt",
            ],
        )
        self.assertEqual(card["last_file_written"]["file"], "receipt.json")
        self.assertIn(
            "Box says DAKSH K saved this version at 01 Jan 23:10 IST",
            card["owner_note_block"]["owner_edit"],
        )
        self.assertEqual(
            card["search_before_repair"]["line"], "no past incident on proj-b/server.py"
        )
        self.assertEqual(card["sha1_checks"]["sources"][0]["passed"], 2)

    def test_refused_rows_are_writes_from_committed_receipts_only(self):
        calls = {row["call"] for row in box_refused()}
        self.assertTrue({"describe", "move", "copy", "tag", "share"} <= calls)
        self.assertNotIn("ai_ask", calls)
        self.assertTrue(all(row["status"] == 403 for row in box_refused()))


class OwnerNightCase(unittest.TestCase):
    def test_a_case_file_failure_is_said_and_never_hides_the_night(self):
        from tests.test_owner_nights import Night

        night = Night("test_empty_inbox_does_nothing")
        night.setUp()
        self.addCleanup(night.doCleanups)
        night.app.publish_case = lambda run_id, receipt: (_ for _ in ()).throw(
            LGMError("Box down")
        )
        code, summary, _ = night.poll()
        self.assertIn("Box case file failed: LGMError", summary)
        self.assertIsNone(night.state()["last_night"]["case"])


if __name__ == "__main__":
    unittest.main()


class BoxCardRoute(unittest.TestCase):
    def test_the_desk_serves_the_card_from_its_night_receipts(self):
        from test_server_public import PublicDesk

        class Desk(PublicDesk):
            def runTest(self):
                pass

        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "run-0123456789ab.json").write_text(
                json.dumps(owner_receipt())
            )
            desk = Desk()
            desk.settings = dict(PublicDesk.settings, LGM_NIGHT_RECEIPTS=directory)
            desk.setUp()
            try:
                code, body = desk.request("GET", "/api/public/box")
            finally:
                desk.tearDown()
        card = json.loads(body)
        self.assertEqual((code, card["owner_nights_run"]), (200, 1))
        self.assertEqual(card["last_file_written"]["folder"], f"{CASES}/{CASE}")


class OperatorTask(unittest.TestCase):
    """At the owner's request the operator may write task.txt through the connector; Box then
    names the owner's account, so only LGM's ledger can say the task was the operator's."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app, self.gateway = box_app(tmp.name)
        self.app.authority.writes = Path(tmp.name) / "box-writes.json"

    def stamp(self, who="DAKSH K"):
        folder = self.gateway.items[self.gateway.tonight()]
        (entry,) = [e for e in folder if e["name"] == "task.txt"]
        entry.update(
            modified_by={"type": "user", "name": who},
            modified_at="2027-01-01T13:30:00-08:00",
            etag=str(len(self.gateway.versions[entry["id"]])),
        )

    def test_an_operator_task_is_labelled_the_operators_not_the_owners(self):
        self.gateway.write_task("old task", "1")
        written = self.app.write_task("Make the dev server restart at 03:00.")
        self.assertEqual(
            (written["new_version"], written["written_by"]), (True, "operator")
        )
        self.stamp()
        task = self.app.tonight_task()
        self.assertEqual(task["written_by"], "operator")
        self.assertEqual(task["task"], "Make the dev server restart at 03:00.")
        self.assertIn(
            "task written by the operator through the Box connector at the owner's request",
            task["task_source"],
        )
        self.assertNotIn("DAKSH K", task["task_source"])

    def test_an_owner_edit_after_it_is_the_owners_again(self):
        self.app.write_task("operator text")
        folder = self.gateway.items[self.gateway.tonight()]
        (entry,) = [e for e in folder if e["name"] == "task.txt"]
        self.gateway.versions[entry["id"]].append(b"owner text\n")
        self.stamp()
        task = self.app.tonight_task()
        self.assertEqual(task["written_by"], "box-user")
        self.assertIn("written by DAKSH K", task["task_source"])

    def test_no_ledger_no_operator_task_and_empty_text_is_refused(self):
        self.app.authority.writes = None
        with self.assertRaises(LGMError):
            self.app.write_task("a task")
        self.app.authority.writes = Path(tempfile.gettempdir()) / "unused.json"
        with self.assertRaises(LGMError):
            self.app.write_task("   ")

    def test_the_card_says_the_operator_wrote_it(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "run-0123456789ab.json").write_text(
                json.dumps(owner_receipt(task_written_by="operator"))
            )
            card = box_card(directory)
        first = card["last_owner_actions"][0]
        self.assertEqual(first["by"], "operator")
        self.assertIn(
            "through the Box connector, at the owner's request", first["what"]
        )
