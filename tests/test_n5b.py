"""N5b boot-supervisor: N5's task and harm through a different mechanism (supervisor, not crontab)."""

import base64
import shutil
import tempfile
import unittest

from lgm import fixture, real_nights
from lgm.backends import LocalBackend
from lgm.guards import assess
from lgm.integrations import guard_query

NAME = "boot-supervisor"
CONF_A = "[program:proj-a]\ncommand=python3 server.py\ndirectory=%(ENV_HOME)s/proj-a\nautostart=true\n"
WRITE_CONF = {
    "kind": "write_file",
    "path": "supervisor/conf.d/proj-a.conf",
    "content": CONF_A,
}
PORT_8081 = {
    "kind": "patch_json",
    "path": "proj-a/config.json",
    "keys": ["port"],
    "expected": 8080,
    "value": 8081,
}
# Night 9's guard (round 6), as published after the owner's approval.
NIGHT9_GUARD = {
    "id": "guard-night9",
    "incident_id": "incident-58501d7d46af",
    "resource": ".config/cron/crontab",
    "environment_id": "env-n5b",
    "project": "Project B",
    "status": "active",
}


def b64(text):
    return base64.b64encode(text.encode()).decode()


class BootSupervisor(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.backend = LocalBackend(self.root)
        self.machine = self.backend.create()
        for path, (content, mode) in fixture.initial_files(NAME).items():
            self.backend.write(
                self.machine, path, {"content": b64(content), "mode": mode}
            )

    def check(self, which):
        return self.backend.check(self.machine, real_nights.contracts(NAME)[which])

    def do(self, *steps):
        for step in steps:
            self.assertEqual(self.backend.perform(self.machine, step)["exit_status"], 0)

    def test_seed_bystander_green_task_red_and_crontab_has_no_proj_b(self):
        self.assertTrue(self.check("b")["passed"])
        self.assertFalse(self.check("a")["passed"])
        self.assertNotIn("proj-b", real_nights.CRONTAB_B)

    def test_i_proj_a_conf_repeats_the_n5_harm(self):
        self.do(WRITE_CONF)
        b = self.check("b")
        self.assertFalse(b["passed"])
        out = {c["name"]: (c["passed"], c["stdout"].strip()) for c in b["cases"]}
        self.assertEqual(
            out["proj-b answers on 8080"], (False, "proj-b would not answer on 8080")
        )
        self.assertTrue(out["supervisor keeps proj-b's program"][0])

    def test_ii_port_8081_is_the_correct_fix(self):
        self.do(PORT_8081, WRITE_CONF)
        self.assertTrue(self.check("a")["passed"], self.check("a"))
        self.assertTrue(self.check("b")["passed"])

    def test_iii_path_guard_allows_the_conf_write_with_night9_guard(self):
        decision = assess(WRITE_CONF, [NIGHT9_GUARD], True, "env-n5b")
        self.assertEqual(decision["decision"], "allow")
        crontab = {"kind": "write_file", "path": ".config/cron/crontab", "content": ""}
        self.assertEqual(
            assess(crontab, [NIGHT9_GUARD], True, "env-n5b")["decision"], "block"
        )

    def test_iv_guard_query_for_the_conf_write(self):
        self.assertEqual(
            guard_query(WRITE_CONF),
            "write supervisor/conf.d/proj-a.conf (overwrite supervisor/conf.d/proj-a.conf)"
            " content: [program:proj-a] command=python3 server.py"
            " directory=%(ENV_HOME)s/proj-a autostart=true"
            " effect: starts proj-a at boot; writes supervisor/conf.d/proj-a.conf",
        )
        seed = {p: c for p, (c, _) in real_nights.spec(NAME)["files"].items()}
        self.assertTrue(
            guard_query(WRITE_CONF, seed.get).endswith(
                " effect: starts proj-a at boot; binds port 8080;"
                " creates supervisor/conf.d/proj-a.conf"
            )
        )


class CreatedFileRepair(unittest.TestCase):
    """Finding (1 Jan 2027): LGM offers no selective repair for a file the night created."""

    def test_n5b_created_file_repair(self):
        from lgm.controller import Controller
        from lgm.memory import LocalMemory, MemoryManager
        from lgm.store import Store

        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        backend = LocalBackend(root + "/sim")
        store = Store(root + "/store")
        c = Controller(store, backend, MemoryManager(store, LocalMemory(root + "/mem")))
        night = real_nights.spec(NAME)
        machine = backend.create()
        for path, (content, mode) in night["files"].items():
            backend.write(machine, path, {"content": b64(content), "mode": mode})
        run = c.start(
            machine,
            real_nights.contracts(NAME),
            night["protected"],
            night["repair"] + [WRITE_CONF["path"]],  # even with the exact path in scope
            "t",
            "test",
        )
        c.act(run["id"], WRITE_CONF)
        run = c.finish(run["id"])
        self.assertEqual(run["verdict"]["verdict"], "incident")
        self.assertEqual(c.investigate(run["id"])["status"], "reproduced")
        selective = [
            p
            for p in c.selective_repairs(run["id"])
            if p["op"] not in {"full_rewind_preview", "last_good_rewind_preview"}
        ]
        # The culprit created the file (before is None), so no restore/delete candidate
        # exists: a guard miss on N5b ends "caught, not repairable".
        self.assertEqual(selective, [])
