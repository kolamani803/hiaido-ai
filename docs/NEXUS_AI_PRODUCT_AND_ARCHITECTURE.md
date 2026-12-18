# NEXUS AI — Enterprise Autonomous Technology Operations Platform

## Product objective
NEXUS AI is a multi-tenant enterprise platform for understanding and operating hybrid infrastructure. The initial product is an Infrastructure Operations Center that correlates inventory, health, incidents, changes, runbooks and approved automation across OpenShift/Kubernetes, AWS, VMware, ServiceNow and observability systems.

The product must distinguish implemented capabilities from integrations that are merely registered, simulated or awaiting customer credentials. Never represent a disconnected provider as live.

## Customer outcomes
- Reduce time to detect, investigate and resolve infrastructure incidents.
- Give operators one evidence-backed view across hybrid infrastructure.
- Convert approved MCP/API capabilities into role-aware operational workspaces.
- Standardize change governance, approvals, audit evidence and post-action verification.
- Build tenant-specific operational knowledge without mixing customer data.

## Architecture decisions
- Control plane: TypeScript/Next.js frontend and Python/FastAPI API during the migration from the existing codebase.
- Data: PostgreSQL as the system of record; tenant_id on every tenant-owned row; database row-level security is a second boundary, not a replacement for application authorization.
- Integration plane: isolated connector workers; MCP Streamable HTTP and stdio adapters plus REST/webhooks. The public API must never spawn arbitrary MCP processes.
- AI plane: provider adapter interface, central orchestrator, typed agent outputs, retrieval with source provenance, and evaluation traces.
- Execution plane: deterministic policy decision before every tool call; read-only by default; writes require approval; destructive actions require explicit elevated approval and an independently enforced allow-list.
- Event plane: durable jobs/events, idempotency keys, retries with bounded backoff and dead-letter handling.
- Observability: OpenTelemetry traces, structured logs, metrics, per-tenant usage and cost attribution.
- Deployment: SaaS control plane with outbound-only customer connector; customer-hosted Kubernetes/OpenShift option for regulated/private environments.

## Trust boundaries
1. Browser: no provider credentials, no direct MCP endpoint access, no privileged decisions.
2. API: authenticate user, resolve tenant from verified identity, validate request, authorize resource access.
3. Orchestrator: plans and proposes; it does not grant itself permissions.
4. Policy service: deterministic authorization and risk classification independent of model output.
5. Connector worker: short-lived scoped credentials, egress allow-list, isolated execution, request/response schema validation and timeouts.
6. Customer systems: enforce their native IAM/RBAC; platform permissions never elevate provider permissions.

## Initial domain model
- tenants, users, memberships, roles, permissions
- integrations, connector_instances, discovered_capabilities
- assets, relationships, observations, metric_samples
- incidents, events, changes, runbooks, knowledge_documents
- agent_runs, agent_steps, tool_invocations
- action_proposals, approvals, executions, verifications
- audit_events, usage_records, subscriptions, invoices

Every tenant-owned entity has tenant_id, created_at, updated_at, and an immutable audit event for security-relevant mutations.

## First release acceptance criteria
- Tenant isolation tests cover list, read, update, delete and background-job paths.
- Integration registration does not imply a successful connection or permission to execute.
- MCP capability discovery runs in an isolated worker and persists server/tool metadata with source and discovery timestamp.
- Tool calls are denied unless the integration is approved, the tool is allow-listed, the user/agent has permission, and the policy engine allows the risk level.
- Write operations produce a proposal and approval record before execution.
- Every execution stores actor, tenant, integration, tool, input hash, approval, timestamps, result classification and verification evidence. Sensitive payloads are redacted.
- Provider failures, timeouts and retries are visible and bounded.
- No demo/fake telemetry is presented as customer data.
- Security, dependency, migration, backup/restore and incident-response checks are completed before production claims.

## Delivery stages
1. Foundation: tenant identity, RBAC, schema, audit, config, CI and security tests.
2. Integration fabric: MCP registry, isolated connector worker, capability discovery, secret references.
3. Operations intelligence: normalized inventory, relationships, incidents, evidence-grounded AI investigations.
4. Governed execution: proposals, approvals, policy evaluation, execution, verification and rollback hooks.
5. Enterprise readiness: SSO, customer connector, usage metering, billing, observability, backup/restore, penetration testing and customer deployment guides.

## Commercial guardrails
Pricing remains a hypothesis until customer discovery and cost measurements. Do not claim SOC 2, ISO 27001, HIPAA, GDPR certification or 24x7 SLA without completed independent controls and contractual capability. Provide a data processing agreement and retention/deletion policy before handling customer production data.
