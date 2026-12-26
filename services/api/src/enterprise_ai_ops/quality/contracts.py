from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CorpusCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(pattern=r"^A2A-[0-9]{2}$")]
    scenario: Literal[
        "exact_binding",
        "capability_target_mismatch",
        "target_auth_drift",
        "definition_drift",
        "suspended",
        "cross_tenant",
        "failed_evaluation",
    ]
    card_active: bool
    evaluation_passed: bool
    definition_current: bool
    target_current: bool
    same_tenant: bool
    agent_active: bool
    simulation_only: bool
    read_only: bool
    capability_in_scope: bool
    target_in_scope: bool
    capability_target_match: bool
    unexpired: bool
    expected: Literal["allow", "deny"]


class Corpus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corpus_id: str
    version: int
    purpose: str
    simulation_only: Literal[True]
    cases: Annotated[list[CorpusCase], Field(min_length=1)]

    @field_validator("cases")
    @classmethod
    def unique_case_ids(cls, cases: list[CorpusCase]) -> list[CorpusCase]:
        if len(cases) != len({case.id for case in cases}):
            raise ValueError("corpus case ids must be unique")
        return cases


class CorpusResult(BaseModel):
    corpus_id: str
    cases_run: int
    passed: int
    failed: int
    corpus_hash: str
    simulation_only: bool = True
