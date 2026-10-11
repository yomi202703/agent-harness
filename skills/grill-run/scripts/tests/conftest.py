import pytest

from grill_harness import Case, build_template, fingerprint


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
