"""Verify the live assignment, measurement, and demo isolation contract."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

if find_spec("httpx") is not None:
    from fastapi.testclient import TestClient
else:
    TestClient = None

from experiments.api import create_app
from experiments.stats import compare
from experiments.store import ExperimentStore


def settings(**overrides):
    return {
        "name": "ИИ или продавец",
        "hypothesis": "ИИ отвечает быстрее",
        "variants": [
            {"id": "a", "name": "ИИ", "weight": 50, "mode": "ai", "delay_seconds": 5},
            {"id": "b", "name": "Продавец", "weight": 50, "mode": "human", "delay_seconds": 0},
        ],
        "metrics": ["reply_rate", "lead_rate", "conversion_rate", "p50_response_seconds"],
        "primary_metric": "reply_rate",
        **overrides,
    }


@unittest.skipIf(TestClient is None, "Install experiments/requirements-dev.txt for HTTP tests")
class ExperimentApiTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "experiments.sqlite3"
        self.store = ExperimentStore(self.path, "stable-local-test-secret")
        self.client = TestClient(
            create_app(self.store, token="test-owner-token"),
            base_url="http://localhost",
            client=("127.0.0.1", 12345),
            headers={"Authorization": "Bearer test-owner-token"},
        )
        self.enterContext(self.client)

    def create(self, **overrides):
        response = self.client.post("/api/experiments", json=settings(**overrides))
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def status(self, experiment_id, status):
        return self.client.post(f"/api/experiments/{experiment_id}/status", json={"status": status})

    def test_api_validates_groups_and_locks_started_drafts(self):
        bad = settings()
        bad["variants"][0]["weight"] = 60
        self.assertEqual(self.client.post("/api/experiments", json=bad).status_code, 422)
        first, second = self.create(), self.create()
        self.assertEqual(self.status(first, "running").status_code, 200)
        self.assertEqual(self.status(second, "running").status_code, 409)
        self.assertEqual(self.client.put(f"/api/experiments/{first}", json=settings()).status_code, 409)
        before = self.store.assign("telegram:11")
        self.assertEqual(self.status(first, "paused").status_code, 200)
        self.assertIsNone(self.store.assign("telegram:11"))
        self.assertEqual(self.status(first, "running").status_code, 200)
        self.assertEqual(self.store.assign("telegram:11"), before)
        self.assertEqual(self.status(first, "completed").status_code, 200)
        self.assertEqual(self.status(first, "running").status_code, 409)

    def test_first_response_and_confirmed_conversion_use_live_participant_denominators(self):
        with patch("experiments.store.uuid4", return_value=UUID(int=1)):
            experiment_id = self.create()
        self.assertEqual(self.status(experiment_id, "running").status_code, 200)
        first_in_arm = {}
        subjects_by_arm = {}
        for value in range(1001, 1021):
            subject = f"telegram:{value}"
            assignment = self.store.assign(subject)
            arm = assignment["variant_id"]
            subjects_by_arm.setdefault(arm, []).append(subject)
            first_in_arm.setdefault(arm, (subject, assignment))
        self.assertEqual(set(first_in_arm), {"a", "b"})

        subject, assignment = first_in_arm["a"]
        recreated_store = ExperimentStore(self.path, "stable-local-test-secret")
        self.assertEqual(recreated_store.assign(subject), assignment)
        self.assertTrue(self.store.record(assignment, "response", key="telegram:18", value=12.5))
        self.assertFalse(self.store.record(assignment, "response", key="telegram:19", value=99))
        self.assertTrue(self.store.record(assignment, "lead", key="telegram:18"))
        self.assertFalse(self.store.record(assignment, "lead", key="telegram:18"))
        self.assertFalse(self.store.record({**assignment, "variant_id": "b"}, "lead", key="fake"))

        body = {"subject": subject, "key": "private-order-29"}
        endpoint = f"/api/experiments/{experiment_id}/conversion"
        self.assertEqual(self.client.post(endpoint, json=body).json(), {"recorded": True})
        self.assertEqual(self.client.post(endpoint, json=body).json(), {"recorded": False})
        self.assertEqual(self.client.post(endpoint, json={**body, "subject": "telegram:999"}).status_code, 404)

        result = self.client.get(f"/api/experiments/{experiment_id}/results").json()
        a, b = result["variants"]
        total_a = len(subjects_by_arm["a"])
        self.assertEqual(a["participants"], total_a)
        self.assertEqual(a["metrics"]["reply_rate"], {"value": 1 / total_a, "numerator": 1, "denominator": total_a})
        self.assertEqual(a["metrics"]["lead_rate"]["numerator"], 1)
        self.assertEqual(a["metrics"]["conversion_rate"]["numerator"], 1)
        self.assertEqual(a["metrics"]["p50_response_seconds"]["value"], 12.5)
        self.assertIsNone(b["metrics"]["p50_response_seconds"]["value"])
        self.assertIsNone(result["comparison"]["reply_rate"]["p_value"])

        with closing(sqlite3.connect(self.path)) as db:
            sql = "\n".join(db.iterdump())
        self.assertNotIn(subject, sql)
        self.assertNotIn("private-order-29", sql)

    def test_demo_records_never_increase_live_counts(self):
        experiment_id = self.create()
        endpoint = f"/api/experiments/{experiment_id}"
        self.assertEqual(self.client.post(f"{endpoint}/simulate", json={"count": 100}).json(), {
            "created": 100, "data": "demo",
        })
        live = self.client.get(f"{endpoint}/results").json()
        demo = self.client.get(f"{endpoint}/results", params={"data": "demo"}).json()
        self.assertEqual(live["data"], "live")
        self.assertEqual(demo["data"], "demo")
        self.assertEqual(sum(row["participants"] for row in live["variants"]), 0)
        self.assertEqual(sum(row["participants"] for row in demo["variants"]), 100)
        self.assertEqual(self.client.put(endpoint, json=settings(name="Новый план")).status_code, 200)
        self.assertEqual(sum(row["participants"] for row in self.store.results(experiment_id, "demo")["variants"]), 0)

    def test_api_rejects_cross_origin_mutation_and_supports_bearer_auth(self):
        response = self.client.post(
            "/api/experiments", json=settings(), headers={"Origin": "https://another.example"},
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.post("/api/experiments", content="{}")
        self.assertEqual(response.status_code, 415)
        with TestClient(create_app(self.store, token="operator-token"), base_url="https://dashboard.example") as remote:
            self.assertEqual(remote.get("/api/experiments").status_code, 401)
            self.assertEqual(
                remote.get("/api/experiments", headers={"Authorization": "Bearer operator-token"}).status_code,
                200,
            )


class ExperimentStatsTests(unittest.TestCase):
    def test_rate_comparison_reports_interval_and_p_value_for_established_sample(self):
        result = compare(
            "conversion_rate",
            {"value": 0.20, "numerator": 20, "denominator": 100},
            {"value": 0.35, "numerator": 35, "denominator": 100},
        )
        self.assertAlmostEqual(result["delta"], 0.15)
        self.assertGreater(result["confidence_low"], 0)
        self.assertGreater(result["confidence_high"], result["delta"])
        self.assertLess(result["p_value"], 0.05)


if __name__ == "__main__":
    unittest.main()
