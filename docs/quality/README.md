# Quality and acceptance

The authoritative acceptance definitions are in
`../implementation/acceptance-test-tracker.md`; this directory holds evaluation
design and results. A test definition is not a result, and simulated/model-generated
results are not production evidence.

Required quality dimensions are: workflow correctness, policy and safety behavior,
tenant isolation, simulation side-effect safety/provenance, provider compatibility,
audit completeness/redaction, reliability, latency, and cost. Quality thresholds
must be approved before M1 scope freeze or explicitly identified as blocking.
