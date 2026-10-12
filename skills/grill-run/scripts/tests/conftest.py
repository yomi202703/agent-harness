import time

import pytest

from grill_harness import Case, build_template, fingerprint, inherited_alarm  # noqa: F401 (autouse)

# Wall clock against the process's own clock. On macOS the monotonic clock and
# the inherited alarm both stop while the machine sleeps, so a run that slept
# shows a short pytest time, a long wall time, and no alarm; production's
# wall-clock step deadlines can expire inside a step that slept.
_STARTED = time.time(), time.monotonic()


def pytest_terminal_summary(terminalreporter):
    slept = (time.time() - _STARTED[0]) - (time.monotonic() - _STARTED[1])
    if slept > 60:
        terminalreporter.write_line(
            f"grill-run suite: the wall clock ran {slept:.0f}s ahead of the monotonic clock; "
            "the machine slept during this run, so wall-clock deadlines may have expired "
            "and the run's timings and failures are not acceptance evidence", yellow=True)


@pytest.fixture(scope="session")
def repo_template(tmp_path_factory):
    """Built once; each test copies it. A test that wrote into it fails the session."""
    template = build_template(tmp_path_factory.mktemp("template") / "repo")
    before = fingerprint(template)
    yield template
    assert fingerprint(template) == before, "a test mutated the shared template repository"


@pytest.fixture
def case(tmp_path, repo_template):
    """Fakes answered in process through Runner's executor seam."""
    return Case(tmp_path, repo_template)


@pytest.fixture
def spine(tmp_path, repo_template):
    """Fakes run as processes through the real invoke boundary."""
    return Case(tmp_path, repo_template, inprocess=False)
