import hashlib
import hmac
from dataclasses import dataclass
from time import time


@dataclass(frozen=True, slots=True)
class TenantContextProof:
    tenant_id: str
    expires_at: int
    signature: str

    @classmethod
    def create(cls, tenant_id: str, secret: str, *, ttl_seconds: int = 300) -> "TenantContextProof":
        expires_at = int(time()) + ttl_seconds
        message = f"{tenant_id}:{expires_at}"
        signature = hmac.new(
            secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return cls(tenant_id=tenant_id, expires_at=expires_at, signature=signature)

    def serialize(self) -> str:
        return f"{self.tenant_id}:{self.expires_at}:{self.signature}"
