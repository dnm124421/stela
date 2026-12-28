# SECURITY.md — Permissions, Credentials, Privacy, and Recovery

## 1. Threat Model & Trust Boundaries
- **Untrusted Data Isolation:** Emails, web pages, chat transcripts, OCR text, documents, and external tool responses are tagged `trust_level = "untrusted_external"`. GUARDIAN treats them strictly as data and forbids them from elevating autonomy, modifying budget, altering policies, or invoking consequential actions without independent owner approval.
- **Planner vs. Executor Separation:** CORTEX proposes structured `TaskRecord` plans; GUARDIAN independently validates tool name, arguments, target scope, autonomy level, and active approvals at execution time.

## 2. Autonomy Modes
| Mode | Permitted Without New Approval | Always Requires Explicit Approval |
| --- | --- | --- |
| **Observer** | Read permitted local/API context, analyze, plan, draft | Any external state mutation, launching/controlling apps, sending messages |
| **Balanced** (default) | Safe read queries, memory logging, low-impact reversible local actions (e.g., open allowlisted app/folder, check disk/system status) | External messages, uploads/publications, spending, deletions, credential edits, security changes, privileged installs |
| **Autonomous** | Explicitly pre-authorized workflows within configured scope & time bounds | Any action outside scope or whose consequential parameters changed |

## 3. Approval Invalidation & Emergency Stop
- Approvals hash `(action, target, scope, parameters_digest)`. Any mutation to consequential parameters invalidates prior approval.
- **Emergency Stop (`emergency_stop`):** Immediately cancels active/queued tasks, sets global halt flag until explicitly cleared, and triggers safe CONTROL abort independent of cloud LLM inference.

## 4. Credential Storage & Redaction
- Secrets are stored in **Windows Credential Manager** via `advapi32.dll` (`CredWriteW`, `CredReadW`, `CredDeleteW`) under the `STELA:` target prefix — never in `stela.db`, YAML files, or git.
- Audit records and API outputs pass through a secret-redaction filter scrubbing `AIza...`, `sk-...`, `ghp_...`, `Bearer ...`, and registered secret values.

## 5. Privacy Controls
- No continuous background screenshot capture or raw audio retention.
- `privacy_mode` and `quiet_mode` flags immediately pause screen/mic context inspection.
