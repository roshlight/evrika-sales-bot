"""Verify explicit panel access permissions and durable, revocable invitations."""

import sqlite3
import stat
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path

from experiments.access import PanelAccess, owner_token_path
from experiments.api import create_app
from experiments.store import ExperimentStore

if find_spec("httpx") is not None:
    from fastapi.testclient import TestClient
else:
    TestClient = None


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


class AccessStorageTests(unittest.TestCase):
    def test_owner_token_is_published_once_with_private_permissions(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "experiments.sqlite3"
            ExperimentStore(path, "tests")
            with ThreadPoolExecutor(max_workers=4) as executor:
                results = list(executor.map(lambda _: PanelAccess(path), range(4)))
            token_file = owner_token_path(path)
            self.assertEqual(stat.S_IMODE(token_file.stat().st_mode), 0o600)
            token = token_file.read_text().strip()
            self.assertTrue(all(result.verify(token).role == "admin" for result in results))
            self.assertEqual(list(Path(temporary).glob("*.token")), [token_file])


@unittest.skipIf(TestClient is None, "Install experiments/requirements-dev.txt for HTTP tests")
class AccessApiTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "experiments.sqlite3"
        self.store = ExperimentStore(self.path, "tests")
        self.owner = bearer("owner-test-token")
        self.client = self.enterContext(TestClient(
            create_app(self.store, token="owner-test-token"),
            base_url="http://localhost",
            client=("127.0.0.1", 12345),
        ))

    def invite(self, name, role):
        response = self.client.post("/api/access", headers=self.owner, json={"name": name, "role": role})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.json()

    def test_all_data_endpoints_require_bearer_even_on_loopback(self):
        for endpoint in ("/api/health", "/api/session", "/api/access", "/api/metrics", "/api/experiments"):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertEqual(self.client.get("/api/session", headers=bearer("unknown")).status_code, 401)
        session = self.client.get("/api/session", headers=self.owner)
        self.assertEqual(session.json(), {"role": "admin", "name": "Владелец"})
        self.assertFalse(owner_token_path(self.path).exists())

    def test_viewer_reads_results_but_cannot_change_experiments_or_invites(self):
        viewer = self.invite("Команда продаж", "viewer")
        headers = bearer(viewer["token"])
        self.assertEqual(self.client.get("/api/session", headers=headers).json(), {
            "role": "viewer", "name": "Команда продаж",
        })

        payload = {
            "name": "Тест",
            "variants": [
                {"id": "a", "name": "A", "weight": 50, "mode": "ai", "delay_seconds": 0},
                {"id": "b", "name": "B", "weight": 50, "mode": "human", "delay_seconds": 0},
            ],
            "metrics": ["reply_rate"],
            "primary_metric": "reply_rate",
        }
        created = self.client.post("/api/experiments", headers=self.owner, json=payload).json()
        experiment = f"/api/experiments/{created['id']}"
        for target in ("/api/experiments", "/api/metrics", experiment, f"{experiment}/results"):
            self.assertEqual(self.client.get(target, headers=headers).status_code, 200)

        self.assertEqual(self.client.get("/api/access", headers=headers).status_code, 403)
        for target, body in (
            ("/api/experiments", payload),
            ("/api/access", {"name": "Попытка", "role": "admin"}),
            (f"{experiment}/status", {"status": "running"}),
            (f"{experiment}/simulate", {"count": 10}),
            (f"{experiment}/conversion", {"subject": "telegram:123", "key": "sale"}),
        ):
            self.assertEqual(self.client.post(target, headers=headers, json=body).status_code, 403)
        self.assertEqual(self.client.put(experiment, headers=headers, json=payload).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/access/{viewer['id']}", headers=headers).status_code, 403)

    def test_admin_tokens_are_one_time_reveals_hashed_and_revocable(self):
        invitation = self.invite("Оператор", "admin")
        delegated = bearer(invitation["token"])
        entries = self.client.get("/api/access", headers=delegated).json()
        self.assertEqual(entries, [{key: value for key, value in invitation.items() if key != "token"}])

        with closing(sqlite3.connect(self.path)) as db:
            self.assertNotIn(invitation["token"], "\n".join(db.iterdump()))
        path = f"/api/access/{invitation['id']}"
        self.assertEqual(self.client.delete(path, headers=delegated).status_code, 409)
        revoked = self.client.delete(path, headers=self.owner)
        self.assertEqual(revoked.status_code, 200)
        self.assertTrue(revoked.json()["revoked_at"])
        self.assertNotIn("token", revoked.json())
        self.assertEqual(self.client.get("/api/session", headers=delegated).status_code, 401)

    def test_local_owner_and_invited_access_survive_api_restart(self):
        self.invite("Постоянный участник", "viewer")
        with TestClient(create_app(self.store, token=""), base_url="http://localhost", client=("127.0.0.1", 12345)):
            token = owner_token_path(self.path).read_text().strip()
        with TestClient(create_app(self.store, token=""), base_url="http://localhost", client=("127.0.0.1", 12345)) as fresh:
            session = fresh.get("/api/session", headers=bearer(token))
            invitations = fresh.get("/api/access", headers=bearer(token))
        self.assertEqual(session.json()["role"], "admin")
        self.assertEqual(invitations.json()[0]["name"], "Постоянный участник")
