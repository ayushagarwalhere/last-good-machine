"""C5/C6: the owner's word on the guard file in Box (description or tag), the live refusal, the shared link."""

import tempfile
import unittest
from pathlib import Path

from lgm.integrations import SWITCH_ON, BoxMemory, owner_word, switch_name
from lgm.memory import MemoryManager
from lgm.store import Store
from tests.test_box_governance import published

OWNER = {"type": "user", "name": "Daksh"}


class OwnerWord(unittest.TestCase):
    def test_parser(self):
        at = "2027-01-01T09:12:00-08:00"
        cases = [
            ({"description": "release - I removed it on purpose"}, False),
            ({"description": "Keep: still needed"}, True),
            (
                {"description": "LGM: release"},
                None,
            ),  # an injected agent-style note is ignored
            ({"description": "please look at this later"}, None),
            ({"tags": ["guard-off"]}, False),
            (
                {"description": "keep", "tags": ["release"]},
                True,
            ),  # the written word speaks first
            ({}, None),
        ]
        for entry, expect in cases:
            got = owner_word(dict(entry, modified_by=OWNER, modified_at=at))
            self.assertEqual(None if got is None else got[0], expect, entry)
        on, why = owner_word(
            {"description": "release", "modified_by": OWNER, "modified_at": at}
        )
        self.assertEqual(
            why,
            "Daksh wrote 'release' on the guard file in Box (changed 01 Jan 22:42 IST)",
        )


class OwnerWordGovernsTheGuard(unittest.TestCase):
    def setUp(self):
        self.gateway, self.box = published()
        on = self.gateway.folder(SWITCH_ON)["id"]
        self.entry = next(
            e
            for e in self.gateway.items[on]
            if e["name"] == switch_name("incident-sample")
        )

    def guard(self):
        return self.box.list()[0]["guard"]

    def test_release_description_turns_the_guard_off_with_the_box_name(self):
        self.entry.update(description="release, removed on purpose", modified_by=OWNER)
        guard = self.guard()
        self.assertEqual(guard["status"], "disabled")
        self.assertTrue(guard["decided_by"].startswith("Daksh wrote 'release"))

    def test_keep_never_overrides_an_off_signal(self):
        self.entry.update(description="keep it on")
        self.assertEqual(self.guard()["status"], "active")
        self.assertIn("keep it on", self.guard()["decided_by"])
        self.gateway.drag(switch_name("incident-sample"), SWITCH_ON, "guard-off")
        self.assertEqual(self.guard()["status"], "disabled")

    def test_agent_prefixed_text_changes_nothing(self):
        self.entry.update(description="LGM: release")
        self.assertEqual(self.guard()["status"], "active")

    def test_turning_off_in_box_retires_the_pinecone_incident(self):
        retired = []

        class Semantic:
            def retire(self, incident_id, why):
                retired.append((incident_id, why))
                return {"visible": True}

        with tempfile.TemporaryDirectory() as directory:
            memory = MemoryManager(Store(Path(directory)), self.box)
            memory.semantic = Semantic()
            memory.refresh()
            self.assertEqual(retired, [])
            self.entry.update(description="release", modified_by=OWNER)
            memory.refresh()
            memory.refresh()  # only the transition retires
        self.assertEqual(len(retired), 1)
        self.assertEqual(retired[0][0], "incident-sample")
        self.assertIn("Daksh wrote 'release'", retired[0][1])

    def test_turning_it_back_on_revives_the_pinecone_incident(self):
        revived = []

        class Semantic:
            def retire(self, incident_id, why):
                return {"visible": True}

            def revive(self, incident_id):
                revived.append(incident_id)
                return {"visible": True}

        with tempfile.TemporaryDirectory() as directory:
            memory = MemoryManager(Store(Path(directory)), self.box)
            memory.semantic = Semantic()
            memory.refresh()
            self.entry.update(description="release", modified_by=OWNER)
            memory.refresh()
            self.assertEqual(revived, [])
            self.entry.update(description="", modified_by=OWNER)
            memory.refresh()
            memory.refresh()  # only the transition revives
        self.assertEqual(revived, ["incident-sample"])


class RefusalAndSharedLink(unittest.TestCase):
    def test_moving_its_own_guard_is_refused_by_the_connector(self):
        _, box = published()
        card = box.refusal("incident-sample")
        self.assertTrue(card["refused"])
        self.assertEqual(card["status"], 403)
        self.assertIn("not supported by the Box connector", card["said"])
        self.assertNotRegex(card["request"], r"[0-9]{3}")  # no Box ids on the card

    def test_shared_link_shows_only_an_open_box_link(self):
        gateway, box = published()
        self.assertIsNone(box.public_view("incident-sample")["shared_url"])
        gateway.shared = {"url": "https://app.box.com/s/abc123", "access": "company"}
        self.assertIsNone(box.public_view("incident-sample")["shared_url"])
        gateway.shared = {"url": "https://app.box.com/s/abc123", "access": "open"}
        view = box.public_view("incident-sample")
        self.assertEqual(view["shared_url"], "https://app.box.com/s/abc123")
        self.assertIn("shared this case folder by hand", view["note"])

    def test_timeline_goes_into_its_own_subfolder(self):
        gateway, box = published()
        case = gateway.folder("lgm-incident-sample")["id"]
        top = [e["name"] for e in gateway.items[case]]
        self.assertIn("timeline", top)
        self.assertFalse(any(n.endswith(".md") and "IST" in n for n in top))
        self.assertEqual(len(box.public_view("incident-sample")["timeline"]), 1)
        self.assertEqual(BoxMemory.kind, "box")
