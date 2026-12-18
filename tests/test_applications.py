"""Verify queue transitions, customer privacy, and scope-specific staff access."""

import hashlib
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path

from applications.store import ApplicationConflict, ApplicationStore
from experiments.access import PanelAccess
from experiments.api import create_app
from experiments.store import ExperimentStore

if find_spec("httpx") is not None:
    from fastapi.testclient import TestClient
else:
    TestClient = None


class ApplicationStoreTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "applications.sqlite3"
        self.store = ApplicationStore(self.path)

    def change(self, row, status, **updates):
        return self.store.update(
            row["number"], status=status, version=row["version"], actor="Operator", actor_id="operator",
            **updates,
        )

    def test_create_once_until_terminal_even_for_concurrent_sources(self):
        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(
                lambda n: self.store.ensure_open(123, source="consultation" if n % 2 else "sales_experiment"),
                range(8),
            ))
        self.assertEqual(len({result["number"] for result in results}), 1)
        self.assertEqual(len(self.store.get(results[0]["number"])["history"]), 1)

        self.change(results[0], "resolved")
        next_request = self.store.ensure_open(123, source="consultation")
        self.assertNotEqual(next_request["number"], results[0]["number"])
        self.assertEqual(self.store.counts()["new"], 1)
        self.assertEqual(self.store.counts()["resolved"], 1)

    def test_customer_result_uses_requester_id_and_excludes_internal_notes(self):
        own = self.store.ensure_open(123, source="consultation")
        self.store.ensure_open(456, source="sales_experiment")
        updated = self.change(own, "in_progress", customer_message="Взяли в работу", internal_note="Private")
        note_only = self.change(updated, "waiting_customer", internal_note="Staff follow-up")
        self.assertEqual(note_only["history"][0]["internal_note"], "Staff follow-up")
        self.assertEqual(note_only["customer_message"], "Взяли в работу")
        shows = self.store.for_customer(123)
        self.assertEqual(len(shows), 1)
        self.assertEqual(set(shows[0]), {"number", "status", "customer_message", "created_at", "updated_at"})
        self.assertEqual(shows[0]["number"], own["number"])
        self.assertEqual(shows[0]["customer_message"], "Взяли в работу")
        self.assertEqual(self.store.for_customer(999), [])
        self.assertEqual(self.change(note_only, "waiting_customer", customer_message="")["customer_message"], "")

    def test_version_conflict_and_invalid_terminal_transition_do_not_change_history(self):
        first = self.store.ensure_open(123, source="consultation")
        closed = self.change(first, "closed")
        with self.assertRaises(ApplicationConflict):
            self.change(first, "in_progress")
        with self.assertRaises(ApplicationConflict):
            self.change(closed, "in_progress")
        self.assertEqual(self.store.get(first["number"]), closed)
        self.assertEqual(len(closed["history"]), 2)

    def test_legacy_roles_and_revocations_survive_concurrent_migration(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """
                CREATE TABLE panel_access (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'viewer')),
                    token_digest TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, revoked_at TEXT
                )
                """
            )
            for role, revoked in (("admin", None), ("viewer", "2026-01-03T00:00:00+00:00")):
                token = f"old-{role}"
                db.execute(
                    "INSERT INTO panel_access VALUES (?, ?, ?, ?, ?, ?)",
                    (role, role, role, hashlib.sha256(token.encode()).hexdigest(), "2026-01-01T00:00:00+00:00", revoked),
                )

        with ThreadPoolExecutor(max_workers=4) as executor:
            migrated = list(executor.map(lambda _: PanelAccess(self.path, "owner-token"), range(4)))
        for panel in migrated:
            self.assertEqual(panel.verify("old-admin").role, "admin")
            self.assertIsNone(panel.verify("old-viewer"))
        for role in ("operator", "developer"):
            added = migrated[0].issue(role, role)
            self.assertEqual(migrated[1].verify(added["token"]).role, role)
        self.assertTrue(next(entry for entry in migrated[0].list() if entry["id"] == "viewer")["revoked_at"])


@unittest.skipIf(TestClient is None, "Install experiments/requirements-dev.txt for HTTP tests")
class ApplicationApiTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "applications.sqlite3"
        self.store = ApplicationStore(self.path)
        self.client = self.enterContext(TestClient(
            create_app(ExperimentStore(self.path, "test-secret"), token="test-owner"),
            base_url="http://localhost",
        ))
        self.owner = {"Authorization": "Bearer test-owner"}

    def credentials(self, role):
        response = self.client.post("/api/access", headers=self.owner, json={"name": "Test " + role, "role": role})
        self.assertEqual(response.status_code, 201)
        return {"Authorization": "Bearer " + response.json()["token"]}

    def test_operator_permissions_filters_and_public_update(self):
        request = self.store.ensure_open(7123456, source="consultation")
        self.store.ensure_open(8123456, source="sales_experiment")
        operator = self.credentials("operator")
        detail = f"/api/applications/{request['number']}"
        self.assertEqual(self.client.get(detail).status_code, 401)
        self.assertEqual(self.client.get(detail, headers=self.credentials("viewer")).status_code, 403)
        self.assertEqual(self.client.get("/api/experiments", headers=operator).status_code, 403)
        self.assertEqual(self.client.get("/api/developer/diagnostics", headers=operator).status_code, 403)
        self.assertEqual(self.client.get("/api/access", headers=operator).status_code, 403)

        listing = self.client.get("/api/applications", headers=operator, params={"query": "7123456"}).json()
        self.assertEqual(listing["items"], [request])
        self.assertEqual(listing["counts"], {"new": 2, "in_progress": 0, "waiting_customer": 0, "resolved": 0, "closed": 0})

        payload = {
            "status": "in_progress", "version": request["version"],
            "customer_message": "Обновление клиенту", "internal_note": "Служебное уточнение",
        }
        response = self.client.patch(detail, json=payload, headers={**operator, "Origin": "http://localhost:5173"})
        self.assertEqual(response.status_code, 200)
        changed = response.json()
        self.assertEqual(changed["history"][0]["actor"], "Test operator")
        self.assertEqual(changed["history"][0]["internal_note"], "Служебное уточнение")
        self.assertEqual(self.store.for_customer(7123456)[0]["customer_message"], "Обновление клиенту")
        self.assertNotIn("Служебное уточнение", str(self.store.for_customer(7123456)))
        self.assertEqual(self.client.patch(detail, json=payload, headers=operator).status_code, 409)

    def test_developer_auth_exposes_only_aggregate_status(self):
        request = self.store.ensure_open(7123456, source="consultation")
        self.store.set_telegram_health("online")
        developer = self.credentials("developer")
        self.assertEqual(self.client.get("/api/session", headers=developer).json()["role"], "developer")
        self.assertEqual(self.client.get("/api/experiments", headers=developer).status_code, 403)
        self.assertEqual(self.client.get("/api/applications", headers=developer).status_code, 403)
        response = self.client.get("/api/developer/diagnostics", headers=developer)
        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["storage"], "ok")
        self.assertEqual(report["applications"]["total"], 1)
        self.assertEqual(report["experiments"], {"total": 0, "running": 0})
        self.assertEqual(report["telegram_status"]["state"], "online")
        self.assertTrue(report["telegram_status"]["checked_at"].endswith("+00:00"))
        self.assertNotIn(request["number"], str(report))
        self.assertNotIn("7123456", str(report))

    def test_application_changes_reject_cross_origin(self):
        request = self.store.ensure_open(123, source="consultation")
        response = self.client.patch(
            f"/api/applications/{request['number']}", json={"version": 1, "status": "closed"},
            headers={**self.owner, "Origin": "https://other.invalid"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.store.get(request["number"])["status"], "new")
