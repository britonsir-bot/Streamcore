import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from security import validate_server_binding
from server_core import create_app, initialize_db


class RemoteAuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "data" / "streamcore.db"
        initialize_db(self.db)
        self.cfg = {
            "security": {
                "authentication_enabled": True,
                "token_secret": "test-auth-secret-" + ("x" * 40),
                "bootstrap_token": "test-bootstrap-token-" + ("y" * 40),
                "allow_loopback_local_access": False,
            },
            "paths": {"media_roots": [], "thumbnails": "thumbs"},
            "search": {"online_youtube_enabled": False, "web_search_enabled": False},
            "crawler": {"enabled": False, "worker_enabled": False},
        }
        self.client = TestClient(create_app(self.cfg, self.root, self.db))

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def bootstrap(self):
        response = self.client.post(
            "/api/auth/bootstrap",
            headers={"X-StreamCore-Bootstrap-Token": self.cfg["security"]["bootstrap_token"]},
            json={"username": "rootadmin", "password": "correct-horse-battery-staple",
                  "device_id": "admin-phone-001", "device_name": "Admin phone"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["data"]

    def pair(self, admin_access, role="player", device_id="player-phone-001"):
        invitation = self.client.post(
            "/api/auth/pairings",
            headers={"Authorization": "Bearer " + admin_access},
            json={"role": role, "expires_in_minutes": 10},
        )
        self.assertEqual(invitation.status_code, 200, invitation.text)
        code = invitation.json()["data"]["code"]
        paired = self.client.post("/api/auth/pair", json={
            "code": code, "username": "viewer1", "password": "viewer-password-123",
            "device_id": device_id, "device_name": "Viewer phone", "platform": "android",
        })
        self.assertEqual(paired.status_code, 200, paired.text)
        return paired.json()["data"]

    def test_remote_binding_requires_authentication_and_secrets(self):
        with self.assertRaisesRegex(ValueError, "authentication is disabled"):
            validate_server_binding("0.0.0.0", {"security": {"authentication_enabled": False}})
        with self.assertRaisesRegex(ValueError, "at least 32"):
            validate_server_binding("100.100.1.2", {"security": {
                "authentication_enabled": True, "token_secret": "short", "bootstrap_token": "x" * 40,
            }})
        validate_server_binding("127.0.0.1", {"security": {"authentication_enabled": False}})
        # The bootstrap secret is needed only for first-time setup and may be removed later.
        validate_server_binding("100.100.1.2", {"security": {
            "authentication_enabled": True, "token_secret": "x" * 40,
        }})

    def test_bootstrap_is_one_time_and_requires_secret(self):
        denied = self.client.post("/api/auth/bootstrap", json={
            "username": "rootadmin", "password": "correct-horse-battery-staple",
            "device_id": "admin-phone-001",
        })
        self.assertEqual(denied.status_code, 401)
        admin = self.bootstrap()
        second = self.client.post(
            "/api/auth/bootstrap",
            headers={"X-StreamCore-Bootstrap-Token": self.cfg["security"]["bootstrap_token"]},
            json={"username": "other", "password": "correct-horse-battery-staple", "device_id": "other"},
        )
        self.assertEqual(second.status_code, 409)
        self.assertEqual(admin["user"]["role"], "admin")

    def test_player_cannot_access_admin_routes(self):
        admin = self.bootstrap()
        player = self.pair(admin["access_token"])
        player_headers = {"Authorization": "Bearer " + player["access_token"]}
        admin_headers = {"Authorization": "Bearer " + admin["access_token"]}
        self.assertEqual(self.client.get("/api/home", headers=player_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/crawler/jobs", headers=player_headers).status_code, 403)
        self.assertEqual(self.client.post("/api/crawler/jobs", headers=player_headers,
                                          json={"url": "https://example.org"}).status_code, 403)
        self.assertEqual(self.client.get("/api/crawler/jobs", headers=admin_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/audit", headers=admin_headers).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/audit", headers=player_headers).status_code, 403)
        self.assertEqual(self.client.post("/api/auth/pairings", headers=player_headers,
                                          json={"role": "player"}).status_code, 403)

    def test_pairing_code_is_single_use_and_device_can_be_revoked(self):
        admin = self.bootstrap()
        invitation = self.client.post(
            "/api/auth/pairings",
            headers={"Authorization": "Bearer " + admin["access_token"]},
            json={"role": "player"},
        ).json()["data"]["code"]
        payload = {"code": invitation, "username": "viewer", "password": "viewer-password-123",
                   "device_id": "viewer-phone", "device_name": "Viewer"}
        paired = self.client.post("/api/auth/pair", json=payload)
        self.assertEqual(paired.status_code, 200)
        replay = self.client.post("/api/auth/pair", json={**payload, "username": "viewer2",
                                                          "device_id": "viewer-phone-2"})
        self.assertEqual(replay.status_code, 400)
        player = paired.json()["data"]
        revoked = self.client.post(
            f"/api/auth/devices/{player['device_id']}/revoke",
            headers={"Authorization": "Bearer " + admin["access_token"]},
        )
        self.assertEqual(revoked.status_code, 200)
        response = self.client.get("/api/home", headers={
            "Authorization": "Bearer " + player["access_token"],
        })
        self.assertEqual(response.status_code, 401)

    def test_login_requires_a_paired_device_and_password(self):
        admin = self.bootstrap()
        self.pair(admin["access_token"])
        good = self.client.post("/api/auth/login", json={
            "username": "viewer1", "password": "viewer-password-123", "device_id": "player-phone-001",
        })
        self.assertEqual(good.status_code, 200)
        bad = self.client.post("/api/auth/login", json={
            "username": "viewer1", "password": "wrong-password", "device_id": "player-phone-001",
        })
        self.assertEqual(bad.status_code, 401)
        unknown_device = self.client.post("/api/auth/login", json={
            "username": "viewer1", "password": "viewer-password-123", "device_id": "not-paired",
        })
        self.assertEqual(unknown_device.status_code, 401)

    def test_refresh_rotates_credentials(self):
        admin = self.bootstrap()
        old_refresh = admin["refresh_token"]
        rotated = self.client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
        self.assertEqual(rotated.status_code, 200, rotated.text)
        self.assertNotEqual(rotated.json()["data"]["refresh_token"], old_refresh)
        self.assertEqual(self.client.post("/api/auth/refresh", json={
            "refresh_token": old_refresh,
        }).status_code, 401)
        self.assertEqual(self.client.get("/api/home", headers={
            "Authorization": "Bearer " + rotated.json()["data"]["access_token"],
        }).status_code, 401)


if __name__ == "__main__":
    unittest.main()
