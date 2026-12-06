from datetime import timedelta
from unittest.mock import patch

from services import launch_gate
from tests.conftest import make_client, register


def test_launch_screen_blocks_members_until_deadline_but_allows_staff(alice, monkeypatch):
    owner = register(make_client(), "owner")
    monkeypatch.setenv("LAUNCH_GATE_ENABLED", "1")
    with patch.object(launch_gate, "datetime") as clock:
        clock.now.return_value = launch_gate.OPEN_AT - timedelta(seconds=1)
        response = alice.get("/")
        assert response.status_code == 200
        assert "THE NEXT CHAPTER" in response.text
        assert response.headers["cache-control"] == "no-store"
        assert alice.post("/post/create", data={"content": "Before launch"}).status_code == 503
        assert "THE NEXT CHAPTER" not in owner.get("/").text
        assert make_client().get("/login").status_code == 200

        clock.now.return_value = launch_gate.OPEN_AT
        assert "THE NEXT CHAPTER" not in alice.get("/").text
        assert "THE NEXT CHAPTER" not in make_client().get("/").text
