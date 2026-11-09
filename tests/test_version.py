import re
from pathlib import Path

import httpx
import respx

import scorimmo
from scorimmo import ScorimmoClient, ScorimmoOAuth

ROOT = Path(__file__).parent.parent
BASE_URL = "https://pro.scorimmo.com"


def test_pyproject_matches_latest_changelog_entry():
    pyproject = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    changelog = re.search(r"^## \[([^\]]+)\]", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert pyproject.group(1) == changelog.group(1)


@respx.mock
def test_client_sends_user_agent():
    route = respx.post(f"{BASE_URL}/api/v2/auth/token").mock(
        return_value=httpx.Response(200, json={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
    )
    ScorimmoClient(email="a", password="b", base_url=BASE_URL).get_token()
    assert route.calls.last.request.headers["User-Agent"] == f"scorimmo-python/{scorimmo.__version__}"


@respx.mock
def test_oauth_sends_user_agent():
    route = respx.post(f"{BASE_URL}/api/v2/oauth/revoke").mock(return_value=httpx.Response(200))
    ScorimmoOAuth(BASE_URL).revoke("token")
    assert route.calls.last.request.headers["User-Agent"] == f"scorimmo-python/{scorimmo.__version__}"
