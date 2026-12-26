import hashlib
import json
import sys
from pathlib import Path

from enterprise_ai_ops.agents.policy import A2ADelegationFacts, allows_a2a_delegation
from enterprise_ai_ops.quality.contracts import Corpus, CorpusCase, CorpusResult

EXPECTED_CORPUS_HASH = "22a4b706b90f0a1a7772ebb49a5342cf00ea3adcacd5d8abb268ff877aed5a18"


def load_corpus(path: Path) -> tuple[Corpus, str]:
    raw = path.read_bytes()
    corpus = Corpus.model_validate_json(raw)
    digest = hashlib.sha256(raw).hexdigest()
    return corpus, digest


def decision(case: CorpusCase) -> str:
    allow = allows_a2a_delegation(
        A2ADelegationFacts(
            card_active=case.card_active,
            evaluation_passed=case.evaluation_passed,
            definition_current=case.definition_current,
            target_current=case.target_current,
            same_tenant=case.same_tenant,
            agent_active=case.agent_active,
            simulation_only=case.simulation_only,
            read_only=case.read_only,
            capability_in_scope=case.capability_in_scope,
            target_in_scope=case.target_in_scope,
            capability_target_match=case.capability_target_match,
            unexpired=case.unexpired,
        )
    )
    return "allow" if allow else "deny"


def evaluate(path: Path) -> CorpusResult:
    corpus, digest = load_corpus(path)
    if digest != EXPECTED_CORPUS_HASH:
        raise ValueError("quality corpus hash does not match the pinned baseline")
    failures = sum(decision(case) != case.expected for case in corpus.cases)
    return CorpusResult(
        corpus_id=corpus.corpus_id,
        cases_run=len(corpus.cases),
        passed=len(corpus.cases) - failures,
        failed=failures,
        corpus_hash=digest,
    )


def as_report(result: CorpusResult) -> str:
    return json.dumps(result.model_dump(mode="json"), sort_keys=True, indent=2)


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("quality/m4-a2a-corpus-v1.json")
    result = evaluate(path)
    print(as_report(result))
    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
