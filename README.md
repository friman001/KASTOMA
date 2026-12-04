# KASTOMA

An existing personalized (vanity) cryptocurrency address service with a Telegram interface, job processing, and external generators. The generator creates a new address and its corresponding private key; gaining access to other people's wallets is not the purpose of this project.

## Status of this directory

**Sanitized source code and documentation, not a ready-to-use distribution.** As of 2026-12-04, this copy includes three existing Python modules. Configuration values, administrator IDs, and credentials have been replaced with environment-variable reads; original comments were omitted during the AST-based transfer (a comment documenting the disabled cloud BTC path was added). Syntax was checked without executing the application. The owner authorized publication of this sanitized copy; engine provenance remains unverified, and EXE files are not included. The cloud BTC entry point is disabled only in this copy; no end-to-end test has been performed. This English revision also replaces misleading interface claims with explicit experimental-status, no-real-funds, and current plaintext-risk warnings; it does not fix the underlying key-handling risks.

The remote system was not changed during preparation. Inspection of the publication contents found no customer results, secrets, real configuration values, logs, databases, archives, or binary engines; the original project's history was not imported. Do not run a second bot instance against the production account.

## Documentation

- [Architecture and evidence boundaries](docs/architecture.md)
- [Preparing a reproducible setup](docs/setup.md)
- [Roadmap for the existing project](docs/roadmap.md)
- [Component provenance and licenses](docs/third-party.md)
- [Publication conditions](docs/publication.md)
- [Verification of this preparation](docs/verification.md)
- [Security](SECURITY.md)
- [Key-security plan](docs/key-security-plan.md)

`.env.example` lists the actual environment-variable names used by this sanitized copy; `.env` files are not loaded automatically. `.gitignore` is an additional safeguard, not a substitute for inspecting contents and history.

## Credits

KASTOMA builds on the vanity-address generation ideas and external engine code of other projects; it does not claim their cryptographic search implementations as its own.

- **[VanitySearch by Jean-Luc Pons and contributors](https://github.com/JeanLucPons/VanitySearch)** supplies the referenced Bitcoin search engine. The observed Python wrapper launches a separately configured executable with `-gpu` (when enabled), `-stop`, and the requested prefix, then parses its output. Upstream's `LICENSE.txt` contains GNU GPL v3.
- **[vanitygen++ by 10gic and contributors](https://github.com/10gic/vanitygen-plusplus)** documents the `oclvanitygen++` family of OpenCL vanity-address engines. KASTOMA's queue runner launches a separately configured executable with coin, device, and pattern arguments (`-C`, `-d`, `-1`, optionally `-i`) and parses results. Upstream's `LICENSE` contains GNU AGPL v3. The original interface instead linked [venomous0x/vanitygen-plusplus](https://github.com/venomous0x/vanitygen-plusplus); that URL returned HTTP 404 during this review and is retained here as a historical reference, not a verified source.

The proven integration is a Telegram interface, subprocess orchestration, queue handling, and result delivery around external executables. This does **not** establish that the engines are unmodified, that KASTOMA is a fork, or which upstream commit produced the installed EXEs. No engine binary or engine source is supplied here; copied fragments and the exact binary provenance remain unresolved. Thanks to the upstream authors and contributors for their work. See [verified license sources, limitations, and obligations](docs/third-party.md#engine-credits-and-license-review) before any distribution or deployment.

## License

The owner has not chosen a license for KASTOMA; the LICENSE file is intentionally absent. This document does not grant permission to redistribute third-party code. The owner's authorization for this publication is neither independent verification of authorship nor a license for further use. Third-party component licenses remain applicable; their evidence is documented in [docs/third-party.md](docs/third-party.md).

## Important before use

**Do not use with real funds.** The code saves and outputs private material, may log the ZIP password, and sends an unencrypted ZIP if encryption fails. These are known, unresolved risks in the transferred code, not a secure release. See [SECURITY.md](SECURITY.md) and the [key-security plan](docs/key-security-plan.md).

Without running the application, you can run `python3 tests/static_checks.py` and `python3 tests/publication_checks.py` to check syntax, configuration, the exact file inventory, and sensitive-data heuristics. Public source code without a chosen license is not a licensed open-source release.
