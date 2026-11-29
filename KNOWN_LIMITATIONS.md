# Known Limitations — SAIL 1.0.0 Genesis

Honest list. Anything not listed here as done should be treated as
not done.

1. **Synapse Ledger is not connected.** The adapter is an explicit
   UNINTEGRATED stub. Governance decisions are recorded in SAIL's own
   SQLite audit log, not in Synapse. When Synapse is ready, replace
   the stub behind the same adapter interface.
2. **Dev-only credentials.** API keys and the HMAC secret are
   placeholders in code (`sail-dev-*`, `sail-dev-hmac-secret-change-me`).
   They must be rotated and moved to secret storage before any
   non-local use.
3. **SQLite, not PostgreSQL.** The store is SQLite in WAL mode. The
   schema maps directly to PostgreSQL, but no PostgreSQL port was
   built or tested in Genesis.
4. **docker-compose.yml was written, not run.** Docker is unavailable
   in this environment, so the compose file and Dockerfile are
   untested.
5. **No rate limiting or lockout.** Repeated failed authentications
   are not throttled in Genesis.
6. **Amendments are proposals only.** `propose_amendment` records a
   proposal; there is no API endpoint that applies a constitutional
   amendment, by design — applying one requires a separate human
   process that is not built yet.
7. **ESCALATED state is defined but unused.** No Genesis code path
   produces ESCALATED; it is reserved for ambiguous-evidence handling
   in a later version.
8. **No persistent server is running.** The backend was started,
   smoke-tested and stopped. To run it, follow README.md.
9. **Single-node SQLite.** No replication or multi-writer hardening
   beyond WAL mode and per-append transactions.
