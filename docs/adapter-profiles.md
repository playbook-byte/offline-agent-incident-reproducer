# Day 3 trace import and minimization

`adapter_profile: recorded-incident-import-v1` adds two pinned offline import subsets. Inputs remain root-confined regular files verified by length/SHA-256, and initial state is independently hashed. All fixtures are original synthetic recordings. No tool, plugin, command or network request executes.

- `recorded-state-events-v1`: exact local event fields id, requires, requires_state, state_patch and outcome. Outcomes are ok, timeout, denied or invalid. Patches are shallow JSON object merges; guards compare canonical typed values (false is not zero).
- `mcp-tool-pairs-2025-06-18-v1`: matching tools/call JSON-RPC 2.0 request/result pairs, object arguments, text result content and explicit boolean isError. The protocol pin is [MCP tools 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/server/tools). Local replay maps isError to invalid, not to a protocol-defined failure taxonomy. This is a wrapper recording, not an MCP trace standard. Protocol-level errors, timeout inference, binary content and live tool execution are unsupported.

Both require explicit state/dependency annotations: an MCP result alone cannot reconstruct application state. Unknown fields are reported as masked ordinal locations and prevent replay; their source remains intact and source SHA-256 is recorded. The normalized event registry must match caller-supplied stub_registry_sha256 before replay. Hashes establish content identity, not authenticity or a signature.

## Failure-preserving minimization

Replay checks preceding event dependencies and typed state guards before applying each immutable recorded patch. It stops at the first non-ok outcome. The target signature is the failing event ID plus category; matching only a generic timeout is insufficient. Once reproduced, deterministic repeated deletion removes one event at a time only when replay still reproduces that signature. Final fixed point is deletion-1-minimal, not a globally minimum trace. At most 128 events bounds work; reference replay assumes all causal requirements are annotated. Unmodelled I/O, timing or hidden dependencies cannot be inferred.

Reports include original/minimized replay identities and state hashes, retained IDs, source/stub hashes, attempts and the minimality status. Values, request/result bodies and patches are not emitted. Select retained IDs from the original recording to materialize a smaller private bundle; recompute its pin before re-import. Omitted irrelevant patches can change the full final state, while declared failure guards and identity remain preserved. This is recorded failure reproduction, not evidence that a live incident is fixed.

Run `offline-agent-incident-reproducer --input examples/day3.json` and `examples/day3-mcp.json`. Use --root only for a trusted selected bundle root. Existing output protection and malformed input exit 2 remain unchanged. Integrity/unsupported-content failures and non-reproduction are completed failed evaluations (exit 1). Day 4 expands the incident corpus separately.
