# Explicit prefix confirmation (offline-tested, not deployed)

## User contract

The existing mainnet address families are BTC legacy P2PKH (`1`), TRON (`T`), Ethereum (`0x`), Litecoin legacy P2PKH (`L`), and Dogecoin P2PKH (`D`). SegWit, other networks and address families are not accepted. The shared `prefix_policy.COINS` preserves the previous limits: five selected characters for Base58 coins, six for ETH. Fixed network markers do not count toward that limit.

Coin selection displays English alphabet, position, case and length rules before input. Input is not stripped, lowercased, truncated, transliterated or substituted. One optional fixed marker is removed explicitly: `TT` means TRX core `T`; to request core `TT`, enter `TTT`. This ambiguity is documented in the prompt and the full result prefix is shown before confirmation. ETH accepts optional `0x`/`0X` without changing core case.

Invalid input receives three deterministic, clearly labeled **replacement alternatives**, not purported transliterations. Each alternative passes the same server validator as ordinary input. Choosing its button explicitly confirms that displayed replacement. A valid input receives its own confirmation button. Re-entry and invalid input consume no quota and create no jobs.

Base58 excludes `0 O I l`. Fixed network version bytes constrain more than just the second character. The complete prefix interval must fit the network range, with separate BTC leading-zero families. This intentionally rejects some partially overlapping boundary prefixes, rather than promising arbitrary alphabet-valid strings work. Interval admission establishes structural compatibility, not a checksum preimage, engine capability, or completion-time guarantee. Rules expose safe interior first-character ranges and explain boundary checks; the remaining positions still undergo full-prefix validation.

Sources: [Base58Check](https://en.bitcoin.it/wiki/Base58Check_encoding), [TRON address format](https://developers.tron.network/docs/account), [Litecoin chain parameters](https://github.com/litecoin-project/litecoin/blob/master/src/chainparams.cpp), [Dogecoin chain parameters](https://github.com/dogecoin/dogecoin/blob/master/src/chainparams.cpp).

## State and backend boundaries

`prefix_confirmation.py` issues random, ten-minute, in-memory capabilities. Callback payloads contain a nonce and option index, never a trusted user-supplied prefix. Stored options bind user, chat, coin, current confirmation session and expiry. A new input/session replaces the nonce; wrong user/chat/coin, expired, forged, old legacy callbacks and repeated clicks cannot queue. The selected core is revalidated and the capability consumed synchronously before the first await. Original input, selected core and engine pattern are distinct state fields; exact mode keeps the original letter case in the engine pattern.

Quota is charged once per accepted generation attempt after confirmation, capability checks, availability and busy checks. It is not refunded for engine errors (consistent attempt-based policy); invalid input, cancellations, replay, busy rejection and blocked ETH consume none. One in-process BUSY reservation serializes confirmed jobs; a finally block releases it on error or a return without a pending delivery; a result awaiting its password retains the reservation. Start/Generate cannot reset that pending delivery. Quota persistence and the existing file queue are not a transactional multi-process system. Run one bot instance. BTC task cancellation reaps its direct subprocess. Queue v2 now retains ownership until a runner stop receipt; see [cancellation protocol](queue-lifecycle.md). Missing acknowledgement keeps BUSY reserved in the stopping phase.

The queue add and runner boundaries independently validate patterns and reject insensitive requests. BTC validates before process launch. Legacy `/test6` direct generation is disabled because it bypassed confirmation and silently changed input. Existing key-storage architecture is unchanged. Welcome/security wording and documentation credits from the base branch remain intact.

## ETH fail-closed deployment blocker

**ETH generation is deliberately disabled in UI confirmation, queue add and runner execution.** No environment switch enables it. Installed engine provenance and native EIP-55 exact-prefix capability have not been established. Upstream support is not attestation of an installed executable. No unknown executable was run, even for help. No production modification, restart, wallet generation or GPU work was performed.

Independent output validation uses the existing pinned `pycryptodomex==3.24.1` Keccak-256 implementation and the [EIP-55 specification](https://eips.ethereum.org/EIPS/eip-55), not NIST SHA3. It requires exactly 40 ASCII hex characters, canonical checksum spelling and an exact case-sensitive selected prefix. Canonical all-lowercase/all-uppercase addresses are accepted when appropriate. Wrong checksum/case/prefix is an integrity failure, never repaired cosmetically. Guards exist before runner success/history, before bot pending-result/Done persistence, and before ZIP creation. Missing verification dependency fails closed. These guards are defensive preparation, not a claim that the disabled ETH pipeline works end to end.

Before enabling ETH: attest binary/source/build provenance; establish native exact-checksum filtering before its first-result stop; authorize isolated test-wallet key/address correspondence checks; test timeout/cancellation/process cleanup and output record framing; review difficulty estimates for checksum letter-case cost. Current runner output accumulation/logging and first-field parsing are unsuitable for a streaming retry fallback. This patch implements no retries and makes no fallback capability claim.

## Offline evidence and limitations

Run in an isolated Python environment with `python-telegram-bot==22.8` and `pycryptodomex==3.24.1` installed:

```sh
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 python tests/static_checks.py
PYTHONDONTWRITEBYTECODE=1 python tests/publication_checks.py
```

Tests use fake Telegram objects, mocked generation entry points and forbidden process launch. They cover all five coins, leading markers, Unicode/control/long input, network interval edges, exact ETH case, eight official public EIP-55 fixtures, dependency absence, callback bindings/expiry/replay, duplicate in-flight clicks, cross-user concurrency, stale coin-menu messages, re-entry, BTC cancellation cleanup, cancel/busy/quota rejection, backend validation and ZIP rejection. Fixtures contain no private keys or client archives. The task's private screenshot address is intentionally not published; public checksum fixtures exercise the same rejection property.

Remaining rollout blockers include engine attestation, native integration and Telegram delivery tests, key/address correspondence, deployed queue-v2 lifecycle verification, and existing security issues documented in SECURITY.md (plaintext storage and ZIP fallback). No feature is production-proven. Review and deployment are separate actions; this branch must not be merged/deployed automatically.
