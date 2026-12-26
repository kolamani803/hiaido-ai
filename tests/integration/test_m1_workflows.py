import os
import time
import unittest
from datetime import UTC, datetime, timedelta
from secrets import token_hex
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx
import jwt
import pytest
from enterprise_ai_ops.api.config import Environment, Settings
from enterprise_ai_ops.api.main import create_app
from enterprise_ai_ops_security.tenant_context import TenantContextProof
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
DEMO_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:demo-organization")
TEST_TENANT = uuid5(NAMESPACE_URL, "enterprise-ai-ops:test-customer")
CONTEXT_KEY = os.environ.get(
    "TENANT_CONTEXT_KEY",
    "replace-with-a-long-random-local-development-only-key",
)


@pytest.mark.integration
@unittest.skipUnless(TEST_DATABASE_URL, "TEST_DATABASE_URL is required")
class M1WorkflowPostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        if TEST_DATABASE_URL is None:
            self.skipTest("TEST_DATABASE_URL is required")
        self.engine = create_async_engine(TEST_DATABASE_URL)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.connector_ids: list[UUID] = []
        self.agent_ids: list[UUID] = []
        self.dashboard_ids: list[UUID] = []
        self.secret = token_hex(32)
        self.settings = Settings(
            environment=Environment.TEST,
            database_url=TEST_DATABASE_URL,
            jwt_secret_key=self.secret,
            jwt_local_issuer="enterprise-ai-ops-local",
            jwt_local_audience="enterprise-ai-ops-api",
            tenant_context_key=CONTEXT_KEY,
        )

    async def asyncTearDown(self) -> None:
        async with self.sessions() as session:
            async with session.begin():
                proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                await session.execute(
                    text("SELECT set_config('app.tenant_context', :proof, true)"),
                    {"proof": proof.serialize()},
                )
                if self.connector_ids:
                    await session.execute(
                        text("DELETE FROM connector WHERE id = ANY(:ids)"),
                        {"ids": self.connector_ids},
                    )
                if self.dashboard_ids:
                    await session.execute(
                        text("DELETE FROM dashboard WHERE id = ANY(:ids)"),
                        {"ids": self.dashboard_ids},
                    )
                if self.agent_ids:
                    await session.execute(
                        text("DELETE FROM agent WHERE id = ANY(:ids)"),
                        {"ids": self.agent_ids},
                    )
        await self.engine.dispose()

    def _headers(self, subject: str, tenant: UUID = DEMO_TENANT) -> dict[str, str]:
        token = jwt.encode(
            {
                "iss": "enterprise-ai-ops-local",
                "sub": subject,
                "aud": "enterprise-ai-ops-api",
                "exp": int(time.time()) + 300,
            },
            self.secret,
            algorithm="HS256",
        )
        return {
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(tenant),
        }

    async def _journey_prefix(
        self,
        client: httpx.AsyncClient,
    ) -> tuple[dict[str, str], dict[str, str], UUID, dict[str, object]]:
        operator = self._headers("demo-operator")
        approver = self._headers("demo-approver")
        connector = await client.post(
            "/api/v1/connectors",
            headers=operator,
            json={
                "name": f"m1-workflow-{uuid4()}",
                "environment": "integration",
                "simulation": True,
                "transport": "in_process",
                "adapter_key": "synthetic",
            },
        )
        self.assertEqual(connector.status_code, 201, connector.text)
        connector_id = UUID(connector.json()["id"])
        self.connector_ids.append(connector_id)
        discovered = await client.post(
            f"/api/v1/connectors/{connector_id}/discoveries",
            headers=operator,
        )
        self.assertEqual(discovered.status_code, 201, discovered.text)
        targets_response = await client.get(
            f"/api/v1/connectors/{connector_id}/targets",
            headers=operator,
        )
        self.assertEqual(targets_response.status_code, 200, targets_response.text)
        targets = targets_response.json()
        self.assertEqual(len(targets), 5)
        for target in targets:
            onboarded = await client.post(
                (f"/api/v1/connectors/{connector_id}/targets/{target['id']}/onboarding"),
                headers=approver,
                json={
                    "approved": True,
                    "credential_ref": (
                        f"secret-manager://simulation/{connector_id}/{target['target_key']}"
                    ),
                    "reason": "integration test synthetic target",
                },
            )
            self.assertEqual(onboarded.status_code, 200, onboarded.text)
            self.assertEqual(onboarded.json()["onboarding_status"], "ready")
            self.assertEqual(onboarded.json()["auth_revision"], 1)
        primary_target = next(item for item in targets if item["target_key"] == "target-primary")
        capabilities = (
            await client.get(
                f"/api/v1/capabilities?connector_id={connector_id}",
                headers=operator,
            )
        ).json()
        reads = [item for item in capabilities if item["operation"] == "read"]
        for capability in reads:
            reviewed = await client.post(
                f"/api/v1/capabilities/{capability['id']}/review",
                headers=approver,
                json={"approved": True},
            )
            self.assertEqual(reviewed.status_code, 200, reviewed.text)
        graph = await client.post(
            "/api/v1/graph/ingest",
            headers=operator,
            json={"connector_id": str(connector_id)},
        )
        self.assertEqual(graph.status_code, 201, graph.text)
        agent = await client.post(
            "/api/v1/agents/build",
            headers=operator,
            json={
                "name": f"m1-investigator-{uuid4()}",
                "capability_ids": [item["id"] for item in reads],
            },
        )
        self.assertEqual(agent.status_code, 201, agent.text)
        self.agent_ids.append(UUID(agent.json()["id"]))
        dashboard = await client.post(
            "/api/v1/dashboards/generate",
            headers=operator,
            json={
                "name": f"m1-dashboard-{uuid4()}",
                "capability_ids": [item["id"] for item in reads],
            },
        )
        self.assertEqual(dashboard.status_code, 201, dashboard.text)
        self.dashboard_ids.append(UUID(dashboard.json()["id"]))
        investigation = await client.post(
            "/api/v1/investigations",
            headers=operator,
            json={
                "connector_id": str(connector_id),
                "target_id": primary_target["id"],
                "query": "commerce service high cpu",
            },
        )
        self.assertEqual(investigation.status_code, 201, investigation.text)
        return operator, approver, connector_id, investigation.json()

    async def test_command_center_simulation_approval_and_execution_are_deterministic(self) -> None:
        app = create_app(self.settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                operator, approver, connector_id, investigation = await self._journey_prefix(client)
                self.assertEqual(investigation["status"], "completed")
                self.assertGreaterEqual(len(investigation["tasks"]), 4)
                self.assertEqual(
                    {finding["kind"] for finding in investigation["findings"]},
                    {"observation", "hypothesis", "recommendation"},
                )
                self.assertTrue(
                    all(evidence["simulation"] for evidence in investigation["evidence_refs"])
                )

                proposal = await client.post(
                    "/api/v1/actions",
                    headers=operator,
                    json={"investigation_id": investigation["id"]},
                )
                self.assertEqual(proposal.status_code, 201, proposal.text)
                proposed = proposal.json()
                approval = proposed["approval"]
                workflow = proposed["workflow_run"]
                self.assertEqual(proposed["proposal"]["connector_id"], str(connector_id))
                self.assertEqual(
                    proposed["proposal"]["operation"],
                    "set_compute_capacity",
                )
                self.assertEqual(
                    proposed["proposal"]["parameters"],
                    {"capacity_units": 12},
                )
                self.assertNotIn(
                    "target_id",
                    (
                        await client.post(
                            "/api/v1/actions",
                            headers=operator,
                            json={"investigation_id": investigation["id"]},
                        )
                    ).request.content.decode(),
                )
                self.assertEqual(workflow["state_history"], ["proposed", "approval_waiting"])

                inbox = await client.get("/api/v1/approvals/inbox", headers=approver)
                self.assertEqual(inbox.status_code, 200, inbox.text)
                self.assertIn(approval["id"], [item["id"] for item in inbox.json()])

                self_approval = await client.post(
                    f"/api/v1/approvals/{approval['id']}/decision",
                    headers=operator,
                    json={
                        "approved": True,
                        "approval_hash": approval["approval_hash"],
                        "approval": approval["approval"],
                    },
                )
                self.assertEqual(self_approval.status_code, 400, self_approval.text)

                mutation = approval["approval"].copy()
                mutation["parameters"] = {"capacity_units": 11}
                changed = await client.post(
                    f"/api/v1/approvals/{approval['id']}/decision",
                    headers=approver,
                    json={
                        "approved": True,
                        "approval_hash": approval["approval_hash"],
                        "approval": mutation,
                    },
                )
                self.assertEqual(changed.status_code, 400, changed.text)

                approved = await client.post(
                    f"/api/v1/approvals/{approval['id']}/decision",
                    headers=approver,
                    json={
                        "approved": True,
                        "approval_hash": approval["approval_hash"],
                        "approval": approval["approval"],
                    },
                )
                self.assertEqual(approved.status_code, 200, approved.text)
                executed = approved.json()["workflow_run"]
                self.assertEqual(executed["status"], "verified")
                self.assertEqual(
                    executed["state_history"],
                    ["proposed", "approval_waiting", "approved", "executing", "verified"],
                )
                self.assertGreater(len(executed["verification"]["checked_postconditions"]), 0)
                self.assertEqual(
                    executed["before_metrics"]["cpu_utilization_percent"],
                    96.0,
                )
                self.assertEqual(
                    executed["after_metrics"]["cpu_utilization_percent"],
                    60.0,
                )
                self.assertTrue(executed["verification"]["independent"])
                self.assertTrue(executed["verification"]["passed"])
                self.assertTrue(executed["before_metrics"]["simulation"])
                self.assertTrue(executed["after_metrics"]["simulation"])

                repeated = await client.post(
                    f"/api/v1/workflow-runs/{workflow['id']}/execute",
                    headers=operator,
                    json={"idempotency_key": workflow["idempotency_key"]},
                )
                self.assertEqual(repeated.status_code, 200, repeated.text)
                self.assertEqual(repeated.json(), executed)

                hidden = await client.get(
                    f"/api/v1/investigations/{investigation['id']}",
                    headers=self._headers("test-operator", TEST_TENANT),
                )
                self.assertEqual(hidden.status_code, 404, hidden.text)
                hidden_approval = await client.get(
                    f"/api/v1/approvals/{approval['id']}",
                    headers=self._headers("test-operator", TEST_TENANT),
                )
                self.assertEqual(hidden_approval.status_code, 404, hidden_approval.text)
                hidden_workflow = await client.get(
                    f"/api/v1/workflow-runs/{workflow['id']}",
                    headers=self._headers("test-operator", TEST_TENANT),
                )
                self.assertEqual(hidden_workflow.status_code, 404, hidden_workflow.text)

        async with self.sessions() as session:
            async with session.begin():
                proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                await session.execute(
                    text("SELECT set_config('app.tenant_context', :proof, true)"),
                    {"proof": proof.serialize()},
                )
                counts = await session.execute(
                    text(
                        """
                        SELECT relname, relrowsecurity, relforcerowsecurity
                        FROM pg_class
                        WHERE relname = ANY(
                            ARRAY[
                                'investigation', 'investigation_task',
                                'remediation_proposal', 'approval_request', 'workflow_run'
                            ]::name[]
                        )
                        """
                    )
                )
                flags = counts.mappings().all()
                self.assertEqual(len(flags), 5)
                self.assertTrue(all(flag["relrowsecurity"] for flag in flags))
                self.assertTrue(all(flag["relforcerowsecurity"] for flag in flags))
                audit_actions = (
                    await session.scalars(
                        text(
                            """
                                SELECT action
                                FROM audit_event
                                WHERE tenant_id = :tenant_id
                                  AND resource_id = ANY(CAST(:resource_ids AS text[]))
                                """
                        ),
                        {
                            "tenant_id": DEMO_TENANT,
                            "resource_ids": [
                                str(investigation["id"]),
                                str(proposed["proposal"]["id"]),
                                str(approval["id"]),
                                str(workflow["id"]),
                            ],
                        },
                    )
                ).all()
                self.assertIn("investigation.create", audit_actions)
                self.assertIn("action.propose", audit_actions)
                self.assertIn("approval.decide", audit_actions)
                self.assertIn("workflow.execute", audit_actions)

    async def test_expired_approval_is_rejected_without_execution(self) -> None:
        app = create_app(self.settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                operator, approver, _, investigation = await self._journey_prefix(client)
                proposal = await client.post(
                    "/api/v1/actions",
                    headers=operator,
                    json={"investigation_id": investigation["id"]},
                )
                self.assertEqual(proposal.status_code, 201, proposal.text)
                bundle = proposal.json()
                approval = bundle["approval"]
                async with self.sessions() as session:
                    async with session.begin():
                        proof = TenantContextProof.create(str(DEMO_TENANT), CONTEXT_KEY)
                        await session.execute(
                            text("SELECT set_config('app.tenant_context', :proof, true)"),
                            {"proof": proof.serialize()},
                        )
                        await session.execute(
                            text(
                                """
                                UPDATE approval_request
                                SET expires_at = :expired
                                WHERE id = :approval_id
                                """
                            ),
                            {
                                "approval_id": UUID(approval["id"]),
                                "expired": datetime.now(UTC) - timedelta(seconds=1),
                            },
                        )
                decision = await client.post(
                    f"/api/v1/approvals/{approval['id']}/decision",
                    headers=approver,
                    json={
                        "approved": True,
                        "approval_hash": approval["approval_hash"],
                        "approval": approval["approval"],
                    },
                )
                self.assertEqual(decision.status_code, 200, decision.text)
                self.assertEqual(decision.json()["approval"]["status"], "expired")
                self.assertEqual(decision.json()["workflow_run"]["status"], "cancelled")
                self.assertIsNone(decision.json()["workflow_run"]["before_metrics"])

    async def test_target_auth_revision_change_invalidates_pending_approval(self) -> None:
        app = create_app(self.settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                operator, approver, connector_id, investigation = await self._journey_prefix(client)
                proposal = await client.post(
                    "/api/v1/actions",
                    headers=operator,
                    json={"investigation_id": investigation["id"]},
                )
                self.assertEqual(proposal.status_code, 201, proposal.text)
                bundle = proposal.json()
                approval = bundle["approval"]
                target_id = approval["approval"]["target_id"]
                changed = await client.post(
                    f"/api/v1/connectors/{connector_id}/targets/{target_id}/onboarding",
                    headers=approver,
                    json={
                        "approved": True,
                        "credential_ref": "secret-manager://simulation/rotated-target-auth",
                    },
                )
                self.assertEqual(changed.status_code, 200, changed.text)
                self.assertEqual(changed.json()["auth_revision"], 2)

                decision = await client.post(
                    f"/api/v1/approvals/{approval['id']}/decision",
                    headers=approver,
                    json={
                        "approved": True,
                        "approval_hash": approval["approval_hash"],
                        "approval": approval["approval"],
                    },
                )
                self.assertEqual(decision.status_code, 200, decision.text)
                self.assertEqual(decision.json()["workflow_run"]["status"], "failed")
                self.assertEqual(
                    decision.json()["workflow_run"]["failure"]["reason"],
                    "connector_target_authentication_changed",
                )

    async def test_a2a_card_evaluation_delegation_and_suspension(self) -> None:
        app = create_app(self.settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                operator, approver, connector_id, investigation = await self._journey_prefix(client)
                agent_id = investigation["agent_id"]
                published = await client.post(
                    f"/api/v1/agents/{agent_id}/cards",
                    headers=operator,
                    json={"expires_in_seconds": 900},
                )
                self.assertEqual(published.status_code, 201, published.text)
                card = published.json()
                self.assertEqual(card["status"], "draft")
                self.assertTrue(card["card"]["simulation"])
                self.assertTrue(card["card"]["read_only"])
                self.assertNotIn("credential_ref", card["card"])

                evaluated = await client.post(
                    f"/api/v1/agent-cards/{card['id']}/evaluations",
                    headers=operator,
                )
                self.assertEqual(evaluated.status_code, 201, evaluated.text)
                self.assertTrue(evaluated.json()["passed"])

                capability = next(
                    item
                    for item in card["card"]["capabilities"]
                    if item["semantic_class"] == "metric.read"
                )
                delegation_request = {
                    "card_id": card["id"],
                    "capability_id": capability["id"],
                    "target_id": capability["target_id"],
                    "input": {"period": "LAST-HOUR"},
                    "idempotency_key": f"a2a-{card['id']}",
                    "expires_in_seconds": 300,
                }
                delegated = await client.post(
                    "/api/v1/agent-delegations",
                    headers=operator,
                    json=delegation_request,
                )
                self.assertEqual(delegated.status_code, 201, delegated.text)
                self.assertEqual(delegated.json()["status"], "completed")
                self.assertTrue(delegated.json()["result"]["evidence"]["provenance"]["simulation"])
                repeated = await client.post(
                    "/api/v1/agent-delegations",
                    headers=operator,
                    json=delegation_request,
                )
                self.assertEqual(repeated.status_code, 201, repeated.text)
                self.assertEqual(repeated.json(), delegated.json())

                wrong_target = next(
                    target
                    for target in (
                        await client.get(
                            f"/api/v1/connectors/{connector_id}/targets",
                            headers=operator,
                        )
                    ).json()
                    if target["id"] != capability["target_id"]
                )
                denied = await client.post(
                    "/api/v1/agent-delegations",
                    headers=operator,
                    json={
                        **delegation_request,
                        "target_id": wrong_target["id"],
                        "idempotency_key": f"a2a-wrong-{card['id']}",
                    },
                )
                self.assertEqual(denied.status_code, 403, denied.text)

                rotated = await client.post(
                    (
                        f"/api/v1/connectors/{connector_id}/targets/"
                        f"{capability['target_id']}/onboarding"
                    ),
                    headers=approver,
                    json={
                        "approved": True,
                        "credential_ref": "secret-manager://simulation/a2a-rotated-target",
                    },
                )
                self.assertEqual(rotated.status_code, 200, rotated.text)
                stale_card = await client.post(
                    "/api/v1/agent-delegations",
                    headers=operator,
                    json={
                        **delegation_request,
                        "idempotency_key": f"a2a-stale-{card['id']}",
                    },
                )
                self.assertEqual(stale_card.status_code, 403, stale_card.text)

                other_cards = await client.get(
                    "/api/v1/agent-cards",
                    headers=self._headers("test-operator", TEST_TENANT),
                )
                self.assertEqual(other_cards.status_code, 200, other_cards.text)
                self.assertEqual(other_cards.json(), [])

                suspended = await client.post(
                    f"/api/v1/agents/{agent_id}/suspend",
                    headers=approver,
                    json={"reason": "M3 suspension verification"},
                )
                self.assertEqual(suspended.status_code, 200, suspended.text)
                self.assertFalse(suspended.json()["active"])
                cards_before_rebuild = await client.get("/api/v1/agent-cards", headers=operator)
                suspended_card = next(
                    item for item in cards_before_rebuild.json() if item["id"] == card["id"]
                )
                self.assertEqual(suspended_card["status"], "suspended")
                rebuild = await client.post(
                    "/api/v1/agents/build",
                    headers=operator,
                    json={
                        "name": suspended.json()["name"],
                        "capability_ids": [item["id"] for item in card["card"]["capabilities"]],
                    },
                )
                self.assertEqual(rebuild.status_code, 403, rebuild.text)
                after_suspension = await client.post(
                    "/api/v1/agent-delegations",
                    headers=operator,
                    json={
                        **delegation_request,
                        "idempotency_key": f"a2a-suspended-{card['id']}",
                    },
                )
                self.assertEqual(after_suspension.status_code, 403, after_suspension.text)
                direct = await client.post(
                    f"/api/v1/agents/{agent_id}/execute",
                    headers=operator,
                    json={
                        "capability_id": capability["id"],
                        "target_id": capability["target_id"],
                    },
                )
                self.assertEqual(direct.status_code, 404, direct.text)

                hidden = await client.post(
                    "/api/v1/agent-delegations",
                    headers=self._headers("test-operator", TEST_TENANT),
                    json={
                        **delegation_request,
                        "idempotency_key": f"a2a-hidden-{card['id']}",
                    },
                )
                self.assertEqual(hidden.status_code, 404, hidden.text)

    async def test_durable_approval_and_workflow_survive_api_restart(self) -> None:
        approval_id: UUID
        approval_hash: str
        approval_binding: dict[str, object]
        workflow_id: UUID
        app = create_app(self.settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                operator, _, _, investigation = await self._journey_prefix(client)
                proposal = await client.post(
                    "/api/v1/actions",
                    headers=operator,
                    json={"investigation_id": investigation["id"]},
                )
                self.assertEqual(proposal.status_code, 201, proposal.text)
                bundle = proposal.json()
                approval_id = UUID(bundle["approval"]["id"])
                workflow_id = UUID(bundle["workflow_run"]["id"])
                approval_hash = bundle["approval"]["approval_hash"]
                approval_binding = bundle["approval"]["approval"]

        restarted_app = create_app(self.settings)
        async with restarted_app.router.lifespan_context(restarted_app):
            transport = httpx.ASGITransport(app=restarted_app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                approver = self._headers("demo-approver")
                loaded = await client.get(
                    f"/api/v1/approvals/{approval_id}",
                    headers=approver,
                )
                self.assertEqual(loaded.status_code, 200, loaded.text)
                self.assertEqual(loaded.json()["approval_hash"], approval_hash)
                self.assertEqual(loaded.json()["approval"], approval_binding)

                decided = await client.post(
                    f"/api/v1/approvals/{approval_id}/decision",
                    headers=approver,
                    json={
                        "approved": True,
                        "approval_hash": approval_hash,
                        "approval": approval_binding,
                    },
                )
                self.assertEqual(decided.status_code, 200, decided.text)
                self.assertEqual(decided.json()["workflow_run"]["status"], "verified")
                restored = await client.get(
                    f"/api/v1/workflow-runs/{workflow_id}",
                    headers=self._headers("demo-operator"),
                )
                self.assertEqual(restored.status_code, 200, restored.text)
                self.assertEqual(restored.json(), decided.json()["workflow_run"])


if __name__ == "__main__":
    unittest.main()
