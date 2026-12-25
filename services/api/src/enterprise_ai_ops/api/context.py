from dataclasses import dataclass


@dataclass(slots=True)
class RequestContext:
    correlation_id: str
    method: str
    path: str
    principal_issuer: str | None = None
    principal_subject: str | None = None
    tenant_id: str | None = None
