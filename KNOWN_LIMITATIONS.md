# Known Limitations — SAIL 1.1.0 (Integration 1)

Honest list. Anything not listed here as done should be treated as
not done.

1. **Synapse Ledger is connected (1.1.0).** Every decision is
   appended to Synapse as a GOVERNANCE_DECISION event and Synapse
   events may be cited as evidence. Failure modes are reported
   honestly (`synapse_recorded: false`, UNKNOWN); SAIL stays
   operable when Synapse is unreachable, by design (CONTRACTS.md
   §8: Synapse is a shared evidence service, not a bottleneck).
2. **Synapse does not enforce SAIL authorization on append.**
   Synapse accepts appends on its shared API key alone; SAIL
   recording into Synapse is not the same as Synapse requiring a
   SAIL decision. Enforcing SAIL authorization at Synapse append
   time is future work.
3. **Dev-only credentials.** API keys and the HMAC secret are
   placeholders in code (`sail-dev-*`, `sail-dev-hmac-secret-change-me`).
   They must be rotated and moved to secret storage before any
   non-local use.
4. **SQLite, not PostgreSQL.** The store is SQLite in WAL mode. The
   schema maps directly to PostgreSQL, but no PostgreSQL port was
   built or tested in Genesis.
5. **docker-compose.yml was written, not run.** Docker is unavailable
   in this environment, so the compose file and Dockerfile are
   untested. The compose file now includes SYNAPSE_BASE_URL and
   SYNAPSE_API_KEY for the Synapse service (template values only).
6. **No rate limiting or lockout.** Repeated failed authentications
   are not throttled in Genesis.
7. **Amendments are proposals only.** `propose_amendment` records a
   proposal; there is no API endpoint that applies a constitutional
   amendment, by design — applying one requires a separate human
   process that is not built yet.
8. **ESCALATED state is defined but unused.** No code path produces
   ESCALATED yet; it is reserved for ambiguous-evidence handling
   in a later version.
9. **No persistent server is running.** The backend was started,
   smoke-tested and stopped. To run it, follow README.md.
10. **Single-node SQLite.** No replication or multi-writer hardening
    beyond WAL mode and per-append transactions.
11. **Aegis, Ralph5Ultra, Oddkin, and Nexus are not connected.**
    No adapters to them exist in SAIL yet (Phase 2,
    Integrations 2–5).
