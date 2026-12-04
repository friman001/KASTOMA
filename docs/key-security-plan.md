# Key security: threat model and migration plan

**Design only, not implemented. Experimental; not for real funds.** This English revision changes documentation, docstrings, and misleading UI claims, not storage or encryption behavior. No production generation, customer-data inspection, deletion, configuration change, or deployment was performed. An encrypted attachment does not mean the service never knew the key.

## Two different goals

1. **No persistent plaintext storage:** the server briefly sees a private key in memory, encrypts it for the customer, and never intentionally writes plaintext to durable storage. This still trusts the operator, host, generator, and runtime.
2. **The server never knows the complete private key:** generation and encryption happen on a customer-controlled device, or an independently reviewed split-key protocol keeps a client secret off the server. Server-side public-key encryption alone cannot meet this goal.

Neither goal is met today. Do not advertise zero retention, non-custodial generation, secure erasure, or guaranteed encryption.

## Current plaintext paths (source audit, not a production inventory)

| Surface | Evidence and consequence |
| --- | --- |
| BTC archive | `SAVE_ALL_TO_TXT=True`; the wrapper appends WIF/HEX to `KASTOMA_DATA_DIR/generated_keys.txt`. |
| Shared queue result history | `TRX/trx_vanity_console.py:run_job` calls `write_history` with `priv`; `KASTOMA_TRX_ROOT/history.jsonl` persists the full key. Wrapper and `vast_worker.run_trx_6char_local` read it back. This path also serves the other advertised OCL coins. |
| Additional OCL archive | `trx_append_found` appends plaintext to `KASTOMA_TRX_ROOT/trx_found_keys.txt`. |
| Temporary delivery files | `send_zip_with_keys` writes a key-bearing `pretty_txt` into `NamedTemporaryFile(delete=False)` in the OS temporary directory, then writes a predictable `{coin}_{core_name}.zip` there. Concurrent jobs may collide. |
| ZIP fallback | `create_password_zip_single` tries pyminizip, then pyzipper AES-256. If both fail, the caller creates and sends a plain `zipfile.ZipFile`. The pyminizip branch's encryption strength has not been established here. |
| Logs and error text | BTC prints generator output when `SHOW_CONSOLE_PROGRESS=True`; the queue runner prints every engine line. `on_text` logs incoming text. Password and text handlers occupy different groups, so password updates can reach the logger even after password handling. Exceptions, raw output, stdout capture, service logs, and support tooling can retain secrets. |
| Process memory | Generator output lines, parsed dictionaries, `USER_STATE.pending_result`, password strings, JSON serialization, archive buffers, upload buffers, and exception frames can hold copies. Successful delivery does not explicitly clear `pending_result`. |
| Legacy cloud path | The BTC entry point returns early in this public copy. Unreachable legacy code redirects plaintext output to remote `/tmp/vs_out.txt` and may include it in errors. SSH helpers remain directly callable and disable host-key verification. Keep this branch disabled. |
| Metadata, not key archives | `state_snapshot.json` persists selected message IDs, not `pending_result`; `quota.json` stores usage data. Queue `jobs/` and `done/` normally store job inputs rather than successful private results. They still expose customer activity and can contain free-form notes. |

`wipe_pending_key` clears a reference and rewrites selected text files by address; it does not purge `history.jsonl`, logs, snapshots, backups, storage remnants, or all memory copies. The ZIP `finally` block attempts unlinking and suppresses failures; abrupt termination bypasses it. Telegram deletion is best-effort. None proves secure deletion.

## Threat model and trust boundaries

Protect private keys and ZIP passwords first; also protect recipient binding, result integrity, customer identifiers, and job metadata. Boundaries are the customer's device, Telegram/Bot API, bot process, queue/IPC, generator subprocess/GPU, host OS/hypervisor, operator access, logging/monitoring, backups, and customer storage.

Threats include a malicious or compromised operator/host/engine, weak RNG, recipient substitution, wrong-customer delivery, cross-job temporary-file collisions, captured plaintext logs, interrupted uploads, duplicate/replayed jobs, crashes, and future compromise of retained ciphertext or recipient secrets. A server generating full keys can copy them before encryption; application cleanup cannot prevent a malicious administrator from doing so. Unknown EXEs can write files, transmit data, retain GPU buffers, or generate predictable keys. No complete zero-retention claim is defensible without understanding and controlling that implementation and its environment.

Telegram bots do not provide end-to-end encrypted secret chats. Today, a password sent to the bot and its ZIP traverse the same service; deleting messages does not remove all Telegram, device, forwarded, or backup copies. In the proposed recipient-key flow Telegram receives ciphertext and metadata, not the decryption secret. Ciphertext retention still matters: later compromise of the recipient private key can expose old attachments. File encryption does not authenticate the sender or prevent replay by itself.

## Existing solutions before custom cryptography

A brief upstream documentation review on 2026-12-04 found existing options; none was installed or integrated for this change:

- **Recommended file format: [age](https://age-encryption.org/), using its [versioned format](https://age-encryption.org/v1) and maintained reference implementation or a vetted compatible implementation such as [rage](https://github.com/str4d/rage).** It provides recipient encryption and a portable file format. Pin a reviewed release, verify provenance/licenses, and test customer-platform interoperability. Do not assume every binding/plugin supports the same recipient types.
- **libsodium/PyNaCl:** [sealed boxes](https://libsodium.gitbook.io/doc/public-key_cryptography/sealed_boxes) provide recipient encryption and integrity but not sender authentication; classical X25519 is not post-quantum secure. Current upstream guidance points new protocols toward KEM plus authenticated encryption. A custom envelope, authentication, and client UI would still need review; prefer the established age format here.
- **Python cryptography AEAD primitives:** AES-GCM or ChaCha20-Poly1305 are appropriate primitives, not complete delivery protocols. Nonce management, derivation, versioning, streaming, recipient binding, and authentication are easy to misuse. Do not compose a new wallet-delivery scheme just because these primitives exist.
- **Password ZIP:** familiar but retains same-channel password exposure, weak-password risks, format ambiguity, and compatibility problems. Never keep it as an automatic fallback. If required later, select one reviewed authenticated format and an independently delivered high-entropy secret, with a separate security review.

Do not invent cryptography, reuse wallet signing keys as encryption keys, or automatically add an operator/recovery recipient. Lost customer decryption keys must mean lost access unless an explicitly approved recovery model changes the trust promise.

## Design comparison and recommendation

| Design | Server sees complete wallet key? | Main trade-off |
| --- | --- | --- |
| Customer generates and encrypts locally | No, if client and update chain are trustworthy | Best fit for the strict requirement; customer supplies compute and verifies the client. A server-delivered web app can be maliciously changed; prefer a signed, independently reviewable offline client. |
| Server generates; customer encrypts after downloading plaintext | Yes | Too late to satisfy confidential delivery or server ignorance; reject as the proposed solution. |
| Server generates; encrypts in memory to customer public key | Yes, transiently | Practical intermediate design for no intentional persistent plaintext; protects stored/transmitted artifacts, not against the server while generating. |
| Reviewed split-key vanity search | Potentially no complete key on server | Requires coin-specific proof, vetted implementation, entropy/combination checks, and independent review. Do not assume existing EXEs implement it or extrapolate BTC support to all coins. |

**Recommendation:** target customer-side generation plus local encryption if “the server never knows the key” is mandatory. If operator-hosted GPU generation must remain, obtain explicit acceptance of transient server access and implement recipient-encrypted, memory-only delivery as a separately reviewed intermediate milestone. Describe it as “no intentional persistent plaintext storage,” never “the server cannot access your keys.”

## Proposed intermediate data flow

1. Customer creates a dedicated encryption identity locally with a reviewed client; the private identity and unlock password never enter Telegram or the server. Customer backs it up offline and proves local decryption works with a nonsecret challenge before generation.
2. Bind exactly one validated public recipient to an authenticated customer and random job ID. Confirm a recipient fingerprint through a trusted channel; a fingerprint displayed only through a compromised bot cannot prevent active substitution. Freeze the binding. Reject invalid, missing, changed, or extra recipients before compute.
3. Run a vetted engine in an isolated short-lived worker with no network egress, no persistent output files, bounded IPC, and no secret-bearing logs. Replace the current file/history queue for secret results; metadata-only queue records may remain. Independently validate address/key correspondence and coin/network before packaging. This is not proof of good entropy.
4. Construct a bounded payload in memory containing format version, random job ID, coin/network, prefix, address, key representation, and intended recipient binding. Encrypt immediately with the selected age implementation. Keep only the finalized ciphertext buffer for delivery; never create `keys.txt`, plaintext archives, or secret-bearing JSON files. Verify encryption/upload libraries do not spool to temporary files through instrumentation.
5. Upload only the completed encrypted file from memory to the bound customer's chat. Use opaque job-based filenames. No raw key in captions, errors, receipts, telemetry, or retry queues. Cryptographic integrity does not establish server identity: use an authenticated job manifest/verified delivery channel and reject replay or wrong-job payloads in the client.
6. Customer downloads and decrypts locally, verifies job/recipient/coin/address and import format, and stores the result offline. A Bot API acknowledgement is not proof of customer download, decryption, or erasure.

### Fail-closed lifecycle

- **Preflight:** reject unavailable encryption, invalid recipient, insufficient bounded memory, or unsupported coin before generation. No plaintext or weaker-cipher fallback.
- **Encryption failure:** send a sanitized error code only, discard buffers, stop worker/process tree, and mark the job failed. Never upload partial or unencrypted buffers.
- **Delivery failure:** retain only ciphertext in RAM for a short owner-approved retry TTL; retry the same immutable ciphertext with bounded exponential backoff and recipient/job binding. Respect API backoff. An ambiguous timeout can mean Telegram already stored the document; retries may produce duplicates, never a different recipient or unencrypted output.
- **Expiry/cancellation:** atomically stop new delivery attempts, terminate/reap all child processes, cancel queued work, close pipes, clear secret references/ciphertext buffers, release locks, and record sanitized status only. Fence late worker results by job generation/token to prevent post-cancellation uploads. Do not promise recall of a Telegram request already in flight.
- **Crash/restart:** no secret-bearing recovery journal. Mark interrupted jobs failed from metadata; require a fresh customer-authorized job rather than key recovery. A process killed between steps may leave memory/OS traces; `finally` is not a crash guarantee.
- **Cleanup errors:** emit nonsecret operational alerts and stop further jobs on the affected worker. Best-effort clearing and process teardown reduce lifetime but cannot prove erasure.

## Host and runtime requirements (future changes, not performed)

Disable or tightly control core dumps, Windows Error Reporting dumps, debugger access, crash uploaders, tracing/APM payload capture, swap/pagefiles, hibernation, VM snapshots, memory dumps, and GPU diagnostics. A RAM filesystem may still swap. Use an isolated worker identity, restricted ACLs, bounded memory, encrypted host storage, no secret-bearing backups, and a reviewed logging allowlist. Inspect library buffering and OS temporary directories under injected failure conditions. Cloud hypervisors and administrators remain in the trust boundary.

Python immutable strings/bytes, JSON copies, allocator reuse, libraries, subprocess buffers, and GPU memory prevent a credible guarantee of complete memory wiping. Native locked buffers reduce exposure but do not retroactively erase copies or remove the host from trust. Full-disk encryption protects a powered-off disk, not a running compromised host.

Existing archives, logs, backups, and customer data require a separate owner-approved retention/incident process. Do not silently delete historical data as part of migration or claim new code erases old copies. Potentially exposed keys require customer-led migration to independently generated wallets; never request their keys.

## Migration gates and offline acceptance tests

1. **Decision gate:** owner chooses the trust goal, supported coins, client platforms, encryption format/recipient type, authentication method, retry TTL, metadata retention, and loss/recovery policy. Select the project license separately; this plan assigns none.
2. **Provenance gate:** establish engine source/build provenance, RNG quality, licenses, and reproducible dependencies. Unknown EXEs block strong confidentiality claims. Keep cloud BTC disabled; any future re-enable needs pinned host keys, safe command construction, isolation, and separate review.
3. **Implementation gate:** in an isolated development branch, replace plaintext history/archive/temp-file paths, remove raw-input/engine/error logging, replace password collection with recipient validation, and implement fail-closed encryption plus the lifecycle above. No automatic production rollout.
4. **Test gate:** use nonsecret synthetic canary strings, not real customer keys. Mock engine and Telegram; instrument file writes, logs, arguments, temporary directories, upload buffers, and error responses. Assert zero plaintext writes/uploads across success, missing crypto backend, malformed recipient, wrong recipient, corruption/truncation, memory pressure, timeout, cancellation, concurrent identical prefixes, duplicate retries, worker death, and restart. Verify recipient decryption and wrong-key/tamper rejection locally. Test message routing against password/key logging. Verify only ciphertext is retried and buffers expire.
5. **Independent review gate:** review client authenticity/recipient binding, address/key verification for each coin, engine behavior, dependency provenance, and host containment. Offline mocks cannot prove unknown EXE behavior or production zero retention.
6. **Release gate:** explicit owner approval, isolated no-funds end-to-end trial, documented rollback that disables generation rather than restoring plaintext fallback, and narrowly monitored rollout. Until then retain experimental warnings and do not use real funds.

Tests shipped with this English revision are syntax/publication checks only. They do **not** implement or certify these security acceptance tests.
