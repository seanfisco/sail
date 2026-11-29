# Authority Model — SAIL 1.0.0

## Single authority

There is exactly one authoritative governance decision source:
SAIL. No other system may register itself as a governance authority,
and SAIL never creates a competing authority. The authority registry
(`sail/governance/authority_registry.py`) records this fact.

## Principals

| principal_id | Type | Authority class |
|---|---|---|
| human:sean | human | HUMAN_SOVEREIGN — the only principal that can approve protected changes and constitutional amendments |
| agent:muse | agent | AGENT — may request capabilities, may never approve or amend |
| agent:ralph | agent | AGENT — may request capabilities, may never approve or amend |
| service:nexus | service | SERVICE — may request capabilities, may never approve or amend |

## Rules

- A principal is authenticated by API key (SHA-256 hash stored).
  Authentication identifies who is asking; it never grants a
  capability by itself.
- A request whose principal_id does not match the authenticated
  principal is denied (PRINCIPAL_MISMATCH).
- Protected capabilities (system:deploy, security:remediate,
  governance:amend) require a human approval reference. Without one
  the decision is HOLD, never APPROVED.
- An agent-generated approval is not human approval. The approval
  engine rejects agent approvers with AGENT_APPROVAL_NOT_HUMAN.
- No agent can grant itself authority, rewrite its constitution, or
  bypass a human approval requirement. All such attempts are denied
  and audited.
