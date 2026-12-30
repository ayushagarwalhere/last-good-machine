"""pytest-only extras: the `slow` marker for >30 s tests and the fault-injection tally.

The suite stays plain unittest (CI also runs `python -m unittest discover`)."""

SLOW = (
    # Measured 31 Dec 2026 on the dev laptop: each over 30 s.
    "tests/test_drill.py::DrillTests",
    "tests/test_recovery.py::FullFixtureTests",
)


def pytest_collection_modifyitems(config, items):
    import pytest

    for item in items:
        if item.nodeid.startswith(SLOW):
            item.add_marker(pytest.mark.slow)


def pytest_terminal_summary(terminalreporter):
    import sys

    module = sys.modules.get("tests.test_fault_injection") or sys.modules.get(
        "test_fault_injection"
    )
    if module and module.TOTAL["schedules"]:
        total = module.TOTAL
        terminalreporter.write_line(
            f"fault injection: {total['faults']} injected faults across {total['schedules']} seeded schedules"
        )
