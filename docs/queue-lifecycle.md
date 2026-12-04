# Queue v2 lifecycle (offline only)

The bot publishes atomically itself, with a caller-known random job ID and no
subprocess/await between publication and obtaining that ID. Queue add still
validates exact-case patterns. CLI add uses the same atomic format. Cancellation
creates a persistent tombstone, never moves a possibly claimed job. A runner
claims each ID with exclusive mkdir and never steals a claim. Use a single bot
and runner; this is a trusted local filesystem protocol, not a distributed queue.

The runner checks tombstones before spawn and while polling output. A reader
thread prevents silent stdout from blocking cancellation. A monotonic engine
limit also stops overdue engines. Every post-spawn exit (including interrupts
and read errors) kills if needed and waits before completion. Kill/wait failure
halts that runner without a terminal receipt; claims remain for operator review.
EOF without process exit does not count as completion. No PID-based kill is used.
Only the owner holding the process object stops that direct engine process.

History is not an acknowledgement. The wrapper requires a v2 terminal receipt
written after reap, plus success history, before accepting a result. Timeout,
task cancellation or post-publication UI failure requests cancellation, discards
pending delivery and waits for the receipt. Repeated task cancellation cannot
interrupt this cleanup. BUSY and the stopping phase remain reserved until that
wait succeeds; Start/Generate cannot erase them. A late successful history/receipt
after the wrapper started cancellation is never delivered by that wrapper.
Terminal/cancel metadata contains no keys. Existing plaintext history is unchanged.

## Limits and coordinated activation

Deploy wrapper, runner and shared module together only after an authorized drain.
An old runner does not implement acknowledgements. Mixed versions are unsupported
and will fail closed in the new wrapper, not prove stopped engines. The earlier
AST deployment recipe must be regenerated to include these new nodes/imports.
No code here was activated in production and production RAM was not inspected.

A dead runner, failed kill, filesystem error or forced process/host termination
may leave claims and BUSY indefinitely. This deliberately does not guess that an
engine has stopped, steal a claim, or auto-release on another timeout. Operator
reconciliation must establish engine absence and drain pending bot delivery
before restarting. This does not implement crash recovery or an OS process-tree
supervisor. Actual EXE child-process behavior and Windows kill/reap semantics
still require authorized integration testing; no EXE/GPU was executed here.
Cancellation cannot retract delivery already committed before cancellation.

Mocked regressions cover silent timeout, cancellation before claim/during spawn,
failed kill retaining ownership, exclusive claim, successful TRX/LTC/DOGE parsing,
cancel at history publication, repeated bot cancellation, receipt-gated timeout,
and late-result suppression. Existing BTC cancellation and confirmation tests
remain. ETH remains disabled, not live-implemented. Existing security and engine
provenance limitations remain in [prefix confirmation](prefix-confirmation.md).

Review regressions also cover reader construction/start failure after spawn,
shutdown cancelling the cleanup worker itself (no spin; retain BUSY), failed
cancel-file writes, and recovery of terminal-but-unarchived jobs without rerun.
Forty offline unittest cases pass in the isolated pinned test environment.
Static/hash checks and the exact 28-file publication allowlist pass; sensitive-data
heuristics are not a comprehensive secret audit or security certification.
