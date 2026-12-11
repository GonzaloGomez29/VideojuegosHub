import pytest

from app.features.auth.sessions import describe_user_agent

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "agent, expected",
    [
        ("Mozilla/5.0 (Windows NT 10.0) Chrome/130.0 Safari/537.36 Edg/130.0", ("Edge", "Windows")),
        ("Mozilla/5.0 (Linux; Android 15) Chrome/132.0 Mobile Safari/537.36", ("Chrome", "Android")),
        ("Mozilla/5.0 (iPhone) FxiOS/141.0 Mobile Safari/605.1.15", ("Firefox", "iPhone")),
        ("Mozilla/5.0 (Macintosh; Intel Mac OS X) Safari/605.1.15", ("Safari", "macOS")),
        ("", ("Unknown browser", "Unknown device")),
    ],
)
def test_describe_user_agent(agent, expected):
    assert describe_user_agent(agent) == expected
