# AI Service document routing

Use this table to select the smallest useful source set. The canonical service
documents are `architecture.md`, `service-integration.md`,
`request-lifecycle.md`, and `checkpoint.md`.

| Task | Read first | Read when needed |
| --- | --- | --- |
| Architecture or boundary | `architecture.md` | `service-integration.md` for provider boundaries |
| Identity, Work, or Integration connection | `service-integration.md` | Owning service contract and adapter source |
| Request, response, queue, worker, or completion | `request-lifecycle.md` | `contracts/api/ai-service-v1.yaml`; source for exact behavior |
| Current status or next work | `checkpoint.md` | `apps/ai-service/.agent/TASKS.md` for engineering history |

## Sources of truth

- Public AI request and response schemas live in
  `contracts/api/ai-service-v1.yaml`.
- Work authorization/context schemas live in
  `contracts/api/work-ai-context-v1.yaml` and the referenced Work contract.
- Integration GitHub context schema lives in
  `contracts/api/integration-service-v1.yaml`.
- Current implementation is established from source, configuration, contracts,
  and relevant test evidence. Architecture documents describe the design and do
  not by themselves prove runtime deployment.

For documentation-only changes, inspect the target and direct references. For
implementation changes, inspect only the source and contracts on the affected
dependency path; do not load the former collection of AI Service documents.
