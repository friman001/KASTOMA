# Publication-copy verification — 2026-12-04

## Historical initial 18-file audit

The results below describe the initial 18-file publication copy, not a fresh verification of the current English revision:

- All 18 publication files were read, including the three Python modules, hidden files, manifests, and tests. Application sources were neither imported nor executed.
- `python3 tests/static_checks.py`: PASS on Python 3.12.3 — parsing/compilation of three modules, environment-variable consistency, empty placeholders, environment-based administrator set, early cloud BTC rejection, source SHA-256 hashes, and prohibited artifacts.
- `python3 tests/publication_checks.py`: PASS — exact 18-file allowlist, no symlinks or binary/control-byte content, UTF-8, syntax of all Python files, JSON, relative Markdown links, and sensitive-data heuristics across all files.
- Checks covered credential/private-key patterns, IPv4, private hostnames, user paths, email, long hex strings, addresses, and WIF-like Base58. Only structured SHA-256 values in the two manifests and two explicitly listed Base58 alphabets were allowed. No other matches requiring removal were found. Heuristics may miss arbitrary, unknown secret formats.
- Manual review confirmed storage of complete private material, generator output, the password-logging risk, and the unencrypted ZIP fallback. These are disclosed limitations, **not remediated vulnerabilities**; see [SECURITY.md](../SECURITY.md).

Specialist tools gitleaks/trufflehog were not installed in the environment; no checks by those tools are claimed. This is not independent certification of security, cryptography, or legal rights. The checks do not generate wallets or call Telegram, GPUs, SSH, or cloud services.

## Current 19-file English revision

This revision translates the documentation and interface into English, adds [key-security-plan.md](key-security-plan.md), and replaces misleading interface assurances with explicit experimental-status, no-real-funds, and current plaintext-risk warnings. The publication inventory therefore increases from 18 to 19 files. These wording changes and the remediation plan do not fix the underlying vulnerabilities.

Fresh checks on Python 3.12.3 for this revision:

- `python3 tests/static_checks.py`: PASS, including refreshed hashes for all three modules.
- `python3 tests/publication_checks.py`: PASS for the exact 19-file inventory, Python syntax/compilation, JSON, relative links, UTF-8/control bytes, secret heuristics, and a new all-file Cyrillic check.
- `git diff --check`: PASS. All changed source hunks and translated documents were reviewed; no Cyrillic remains in publication files.
- Comparing each application module against the initial commit after normalizing string constants produced identical AST structure. This verifies unchanged non-string structure, not identical runtime behavior or protocol compatibility by itself. Manual diff review confirmed that only docstrings and user-facing safety wording changed in the three modules.
- CLI commands/options, environment names, callback data, state/JSON keys, filenames, regexes, and engine-output markers remain unchanged. In particular, `Added job`, `Address:`, `Privkey`, `Priv (WIF):`, and related parser strings are protocol contracts, not translation targets. No Cyrillic protocol exception was needed.
- Dependency evidence and third-party license hashes were preserved unchanged. No license was added.

These are offline publication checks, not tests of the security design's acceptance criteria. Application modules were not imported, wallets were not generated, and no Telegram/GPU/cloud calls were made.

## Git and export boundaries

This directory has a separate Git root; the parent history is not imported. Before the initial publication, `gh` confirmed the owner's account and the PUBLIC repository `friman001/KASTOMA`; `git ls-remote` and fetch found no existing refs. Only explicitly listed files are published; force push is not used. The final staged tree and single new commit are checked before push, and the remote SHA and tree afterward. The specific SHA is available in GitHub history, rather than as a self-referential hash within this document.

## Inherited evidence, not repeated in this audit

`source-integrity.json` records sanitized-module hashes and the preceding AST-based transfer. `remote_ast_roundtrip_equal` refers to an earlier round-trip check; it does **not** mean the published file is byte-for-byte identical to production. Environment substitutions and cloud BTC disabling are listed separately. The initial local audit confirmed only the local module hashes; subsequent English source changes require refreshed hashes and separate verification.

`dependency-evidence.json` and [third-party.md](third-party.md) preserve results from the earlier inspection of the installed Python 3.11.9 environment, including license metadata and notice hashes. This publication audit did not access production again or recheck installed packages; a clean installation and wheel provenance remain unverified.

## Not verified

End-to-end Telegram → queue → generation → key/address verification → delivery; application imports; execution of external EXE files; dependency reproducibility; cryptographic security; and operation of all advertised coins. EXE files and third-party packages are not supplied. Production, OpenClaw, and system configuration were not changed; there were no generation jobs, rentals, payments, or restarts.

## Explicit prefix confirmation

See [offline prefix UX evidence and deployment blockers](prefix-confirmation.md). This branch adds mocked tests, not production verification.
