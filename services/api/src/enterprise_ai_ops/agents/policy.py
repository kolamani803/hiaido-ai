from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class A2ADelegationFacts:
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

    def allows_delegation(self) -> bool:
        return all(
            (
                self.card_active,
                self.evaluation_passed,
                self.definition_current,
                self.target_current,
                self.same_tenant,
                self.agent_active,
                self.simulation_only,
                self.read_only,
                self.capability_in_scope,
                self.target_in_scope,
                self.capability_target_match,
                self.unexpired,
            )
        )


def allows_a2a_delegation(facts: A2ADelegationFacts) -> bool:
    return facts.allows_delegation()
