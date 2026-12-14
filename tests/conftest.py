import pytest

import lambda_function as lf
from tests.fake_familywall import FakeFamilyWall
from tests.helpers import SKILL_ID, USER_ID

ENV_VARS = (
    "FW_EMAIL", "FW_PASSWORD", "FW_LIST_ID", "FW_LIST_NAME", "FW_SPLIT_AND",
    "FW_BASE_URL", "ALEXA_SKILL_ID", "ALEXA_USER_IDS",
)


def _reset_module_state():
    lf._reset_session()
    lf._state["list_id"] = None
    lf._state["list_name"] = None


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Every test starts with no configuration and no FamilyWall session."""
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    _reset_module_state()
    yield
    _reset_module_state()


@pytest.fixture
def fw(monkeypatch):
    """A running fake FamilyWall server, with valid credentials configured."""
    fake = FakeFamilyWall().start()
    monkeypatch.setattr(lf, "BASE_URL", fake.url)
    monkeypatch.setenv("FW_EMAIL", fake.email)
    monkeypatch.setenv("FW_PASSWORD", fake.password)
    yield fake
    fake.stop()


@pytest.fixture
def alexa_allowed(monkeypatch):
    """Configure the skill to accept the test skill and test user."""
    monkeypatch.setenv("ALEXA_SKILL_ID", SKILL_ID)
    monkeypatch.setenv("ALEXA_USER_IDS", USER_ID)
