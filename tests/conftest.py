import pytest

from app import familywall
from tests.fake_familywall import FakeFamilyWall
from tests.helpers import SKILL_ID, USER_ID

ENV_VARS = (
    "FW_EMAIL",
    "FW_PASSWORD",
    "FW_LIST_ID",
    "FW_LIST_NAME",
    "FW_SPLIT_AND",
    "FW_BASE_URL",
    "ALEXA_SKILL_ID",
    "ALEXA_USER_IDS",
)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Every test starts with no configuration and no FamilyWall session."""
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    familywall.reset()
    yield
    familywall.reset()


@pytest.fixture
def fw(monkeypatch):
    """A running fake FamilyWall server, with valid credentials configured."""
    fake = FakeFamilyWall().start()
    monkeypatch.setenv("FW_BASE_URL", fake.url)
    monkeypatch.setattr(familywall, "WEB_CONFIG_URL", fake.url + "/config/fiz_config.js")
    monkeypatch.setenv("FW_EMAIL", fake.email)
    monkeypatch.setenv("FW_PASSWORD", fake.password)
    yield fake
    fake.stop()


@pytest.fixture
def alexa_allowed(monkeypatch):
    """Configure the skill to accept the test skill and test user."""
    monkeypatch.setenv("ALEXA_SKILL_ID", SKILL_ID)
    monkeypatch.setenv("ALEXA_USER_IDS", USER_ID)
