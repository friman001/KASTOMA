# Publication conditions

The owner authorized publication of the sanitized copy in the single public repository [friman001/KASTOMA](https://github.com/friman001/KASTOMA). GitHub authorization was checked through the configured `gh`; tokens were neither extracted nor included in files. The earlier GitHub-connection blocker has been resolved.

## Inventory and boundaries

The exact allowlist is in `tests/publication_checks.py`: three sanitized Python modules, documentation, two evidence manifests, observed requirements, two safe static tests, `.gitignore`, and an empty `.env.example`. The initial audited publication contained 18 files; the current English revision adds the key-security plan for a total of 19 files. This directory has its own Git root, without the parent workspace's history, logs, customer results, credentials, EXE files, or other binaries. Before preparing the initial commit, the remote repository was checked and had no refs. If concurrent commits occur, a normal push must reject the update; do not rewrite someone else's history.

Content checks and their limitations are described in [verification.md](verification.md). Publicly available source code is not necessarily a safe or reproducible release.

## Outstanding limitations

- The owner has not selected a project license: LICENSE is intentionally absent. This is publicly available source code, **not a licensed open-source release**. Authorship of individual fragments and third-party rights have not been independently verified; the owner's permission for this publication does not replace those checks.
- EXE provenance is unverified; these files are not distributed. License evidence for separately installed dependencies is recorded in [third-party.md](third-party.md) and is not a legal opinion.
- Observed requirements are provided, but there is no verified lockfile, clean installation, or end-to-end test.
- The cloud BTC entry point is disabled only in this copy. SSH helpers are not isolated against direct invocation.
- The code's underlying behavior stores keys in plaintext; ZIP encryption is not guaranteed, an unencrypted fallback exists, and passwords may be logged. This English revision replaces the old misleading interface text with explicit warnings about experimental status, real funds, and current plaintext risks. Those wording changes do not fix the vulnerabilities; do not run this code with real funds.

No technical blockers were identified for publishing the audited inventory. Fresh checks of the current 19-file English revision are recorded separately from the historical audit in verification.md. The limitations above remain mandatory, separate tasks for an operational release; publication does not resolve them.
