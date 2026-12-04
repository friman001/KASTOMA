# Architecture of the existing project

## Confirmed components

- `kastoma_vanity_wrapper.py`: an asynchronous Telegram interface using python-telegram-bot, quotas and state, and generator calls. Imports include `vast_worker`, `pyzipper`, and `pyminizip`; an import alone does not establish that a path is required or reachable.
- `TRX/trx_vanity_console.py`: a separate runner for the `jobs/done` file queue, result processing, and external-process execution through subprocess.
- `VanitySearch.exe`: an external BTC generator identified in an earlier inspection.
- `oclvanitygen++.exe`: an external engine used for TRX in an earlier isolated test.
- `vast_worker.py`: a cloud-GPU helper module; execution, rental, and integration are unverified, and the cloud entry point is forcibly disabled in staging. The module itself is included for review.
- Windows Task Scheduler and BAT watchdogs: process startup and process-presence checks. These are not user-facing service-availability monitoring.

The intended user journey is Telegram → handler → generation (via a file queue for TRX) → result processing → delivery. The complete chain has not been verified; the exact state model and queue protocol require a separate source review.

## Trust boundaries

Telegram input, the local queue, external processes, and private-material delivery are separate security boundaries. The generator and service may have access to the complete private key; this is a significant trust risk. Non-custodial operation or secure storage must not be promised without changing the model and obtaining independent verification.

Keys, job results, history, and archives are not source code. They must never enter the public repository, including test keys. Real user identifiers, infrastructure addresses, and local paths are also excluded from publication.

## Existing quality evidence

An earlier BTC CLI smoke test included an independent key-to-address correspondence check; the TRX test checked only the address checksum and key format. These tests were not repeated during repository preparation and do not establish that Telegram, payments, delivery, or load handling work. ETH/LTC/DOGE are not claimed as confirmed integrations.

The watchdog retains risks: process-query failures are treated as absence, substring matching is insufficiently precise, and restart-request results are not checked. No fixes to the running system were made here.

## Risks visible in the transferred code

`SAVE_ALL_TO_TXT=True` saves private material; `history.jsonl` also contains keys. The original “bot does not store keys” interface text contradicted this behavior. This English revision replaces misleading claims with experimental-status, no-real-funds, and plaintext-risk warnings; it does not remediate storage. The cloud helper contains an SSH path blocked by an early return, with `StrictHostKeyChecking=no` and potential key output on error; do not enable it without redesign. An unencrypted ZIP fallback, incoming-text logging (including a password risk), and non-unique temporary ZIP filenames were also identified; see [SECURITY.md](../SECURITY.md). This is a transfer of existing code, not a fix for all vulnerabilities.
