# Security

This is a published, sanitized source copy, not a supported secure release. Audits of cryptography, storage, and the complete user journey have not been completed. See the [key-security plan](docs/key-security-plan.md) for planned remediation; a plan is not evidence that these protections are implemented.

## Never publish

Private keys or seed phrases, tokens, passwords, real user identifiers, access configuration, customer addresses or results, queues, history, databases, logs, or wallet archives. Even a test wallet's key must not appear in reports, CI, issues, or Git history. Use empty values and synthetic data without usable private material in examples.

## Reporting a vulnerability

A public security-reporting contact has not yet been configured. Do not post sensitive reproduction details in public issues. Ask the owner for a private channel; until it is confirmed, share only an anonymized description of the issue class, without secrets, customer information, or network addresses. The owner should establish private reporting and update this section with a verified contact method.

## Exposure response

Treat an exposed credential as compromised and rotate it through the provider's official mechanism; removing it from a file is not enough. An exposed private key cannot be “rotated” for the same address: the funds' owner must safely move them to a new, independently generated wallet. Do not ask the user for their key or transfer funds on their behalf as part of repository preparation.

## Operational restrictions

Do not start a second polling instance of the production Telegram bot. Do not use real funds in tests. Do not trigger generation or rentals from documentation checks. A service that stores and transfers a complete key requires an explicit trust model; an encrypted archive does not remove the service's access to the key.

## Known source-code risks (not fixed by publication)

- Complete keys are saved in text files and `history.jsonl`, and generator output is printed to the console. The original interface's “we do not store keys” claims were false. This English revision replaces those claims with explicit warnings; the underlying storage and output behavior remains unsafe.
- The `on_text` handler logs incoming text; routing through different handler groups can allow a ZIP password to be logged.
- If both encryption methods fail, `send_zip_with_keys` creates and sends a **plain, unencrypted ZIP**.
- ZIP filenames in the shared temporary directory depend on the prefix rather than a unique job identifier; isolation between concurrent deliveries has not been demonstrated. Deleting messages or files does not guarantee destruction of every copy of a key.
- Only `run_btc_6char` rejects execution before cloud actions. Auxiliary SSH functions remain directly callable; this is not a sandbox. They disable host-key verification, and code unreachable through the entry point interpolates `prefix` into a shell command and may return private output in an error.

The publication audit checks for existing secrets in the repository, not whether executing this code is safe. Do not enable the cloud path or run against real data until separate remediation and verification are complete.
