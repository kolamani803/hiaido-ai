from dataclasses import dataclass
from enum import StrEnum


class DataPlane(StrEnum):
    LIVE = "live"
    SIMULATION = "simulation"


@dataclass(frozen=True, slots=True)
class TenantScope:
    tenant_id: str
    environment_id: str
    data_plane: DataPlane

    def __post_init__(self) -> None:
        if not self.tenant_id.strip() or not self.environment_id.strip():
            raise ValueError("tenant and environment identifiers must be non-empty")

    @property
    def audit_key(self) -> str:
        return f"{self.tenant_id}:{self.environment_id}:{self.data_plane.value}"

    def require_simulation(self) -> None:
        if self.data_plane is not DataPlane.SIMULATION:
            raise PermissionError("this operation is simulation-only")
