# Roadmap

Continue the existing KASTOMA project; do not build a replacement under the guise of transferring it.

## 1. Safe repository

- Obtain rights-holder confirmation and the owner's license choice.
- Rotate previously exposed credentials: rotation has not yet been confirmed; do not reuse old values.
- Manually sanitize and review sources before export; repeat secret checks across all files and future Git history.
- Record engine provenance, exact dependency versions, and license obligations.
- Acceptance criterion: reviewed code and synthetic fixtures only, reproducible dependencies, an agreed license, and an authorized publication tool connected.

## 2. Stability and verifiable results

- Watchdog: report UNKNOWN on detection errors, match the exact script, verify startup, and prevent duplicates.
- Handle queue errors, timeouts, and process interruption without leaking keys.
- Independently verify TRX key-to-address correspondence; then perform an agreed end-to-end test.
- Acceptance criterion: tests for success and failure paths, no duplicate polling, and confirmed delivery without funds.

## 3. Key security

- Define a threat model for generation, storage, archiving, transmission, and deletion.
- Evaluate options in which the service never receives the user's complete key; do not claim they are implemented.
- Follow the [key-security plan](key-security-plan.md), keeping planned work distinct from verified protections.
- Acceptance criterion: documented trust limitations, a minimal-retention policy, and review by an independent specialist.

## 4. Usability and economics

- Measure wait times, add job cancellation/status, and perform load tests.
- Establish actual compute costs before discussing GPUs or rentals.
- Payments, pricing, presentation, and content require a separate owner decision and tests; this plan does not automatically authorize any spending.
