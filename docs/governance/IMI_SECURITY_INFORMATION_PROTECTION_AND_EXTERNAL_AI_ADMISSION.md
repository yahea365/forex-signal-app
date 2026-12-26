# IMI Security & Information Protection Office
## Governance charter and external-AI admission criteria

**Status:** Proposed governance baseline; documentation-only change.  
**Scope:** Independent Market Intelligence (IMI) only. This document does not authorize changes to ELIA QUANT, ELIA98, live trading, production services, or the in-progress QWEN audit.

## 1. Mandate

Establish a permanent, cross-organizational Security & Information Protection Office (SIPO / حراست و امنیت اطلاعات) with oversight across every IMI department, signal family, AI adviser, tool, research workflow, quality process, report archive, and deployment workflow.

The Office reports security findings directly to the Chief and the project owner. It is organizationally independent of the four signal families, QWEN/Ollama, any external AI adviser, the Invention Lab, and the Quality Office. No department or AI may overrule a security hold.

## 2. Core responsibilities

1. Prevent unauthorized disclosure of source code, algorithms, signal-generation logic, decision rules, research methods, infrastructure topology, credentials, customer information, and commercial plans.
2. Classify information before it is stored, shared, exported, logged, or sent to any external service.
3. Enforce least privilege, read-only-by-default access, separation of duties, and explicit approval for exceptional access.
4. Review data flows, API integrations, plugins, CI/Runner workflows, repositories, logs, backups, reports, and third-party terms.
5. Detect and record suspected leakage, credential exposure, unauthorized access, unexpected outbound traffic, and policy violations.
6. Coordinate containment, evidence preservation, impact assessment, recovery, and post-incident lessons.
7. Maintain an auditable register of approvals, exceptions, security reviews, incidents, and remediation actions.
8. Conduct periodic security reviews and report unresolved risks to the Chief and project owner.

## 3. Information classification and external sharing

### Prohibited from external AI services
- Complete or partial proprietary source code, patches, diffs, stack traces that expose internals, and repository contents.
- Signal-generation algorithms, thresholds, weights, feature engineering, proprietary indicators, strategy rules, and Chief decision logic.
- Internal architecture diagrams, private endpoint names, infrastructure maps, database schemas, deployment details, and non-public operational runbooks.
- Credentials, API keys, tokens, cookies, private URLs, SSH material, personal data, customer data, and account identifiers.
- Unredacted internal audit reports, incident evidence, private research notes, and unreleased commercial plans.

### Eligible only after local sanitization and approval
- Aggregated, non-identifying quality metrics.
- Generic system-health summaries with hostnames, paths, identifiers, and implementation details removed.
- Abstracted descriptions of general engineering or research questions that reveal no proprietary method.
- Public-market facts and public economic information.

### Public information
Publicly available information may be used for external research, subject to provider terms and normal security review.

**Default-deny rule:** No information is sent to an external AI unless it is explicitly classified as externally shareable, sanitized locally, and approved by the security gate. A prompt instruction alone is not a security control.

## 4. Mandatory security gate for every external AI request

Before any request leaves IMI:
1. Build the request from an allowlisted schema; do not export arbitrary files or free-form internal reports.
2. Apply local redaction and secret scanning.
3. Remove names, repository paths, hostnames, internal identifiers, unique strategy descriptions, and unnecessary metadata.
4. Reject the request if it contains code, credentials, proprietary logic, personal data, or uncertain content.
5. Record the data classification, destination provider/model, purpose, approval, and request identifier without storing sensitive payloads in logs.
6. Permit outbound traffic only through the approved server-side gateway.
7. Store the returned assessment internally; validate it before it enters the permanent decision record.

If the sanitization or classification service is unavailable, external transmission is blocked (fail closed).

## 5. External AI adviser admission criteria

No provider or model is admitted merely because it advertises a free tier. The proposed GroqCloud adviser must pass all checks below before activation:

### Commercial and operational
- A genuinely usable no-cost API tier is available for the intended use; quotas, rate limits, model availability, and expiry conditions are documented.
- No paid upgrade, billing method, or paid fallback is enabled by default.
- Quota exhaustion causes a safe pause and local queueing, not an automatic paid switch.
- Usage is metered and budget alerts are configured; permitted spend is zero unless separately approved by the owner.

### Privacy and data handling
- Current official terms and privacy documentation are reviewed and archived.
- Retention, abuse monitoring, human review, training use, subprocessors, data location, and deletion terms are explicitly checked.
- Zero Data Retention is treated as a claim to verify for the exact account, endpoint, and model; it is not assumed.
- No proprietary or confidential IMI content is sent, even if a provider offers ZDR.
- The provider receives only sanitized, allowlisted summaries.

### Technical and security
- API key is held only in server-side secret storage; never in an APK, browser bundle, Git repository, logs, or prompts.
- Egress is restricted to the approved gateway and provider endpoints.
- External adviser has no direct access to GitHub, VPS shell, databases, Redis, files, Runner, production services, or trading systems.
- No tool execution, code modification, deployment, signal publication, or trade execution permissions.
- Responses are treated as untrusted input, validated, and stored as advisory material only.
- Provider outage, quota exhaustion, malformed output, or security-gate failure cannot affect QWEN audit execution or production operation.

### Capability and governance
- Demonstrated quality on a fixed, non-confidential evaluation set.
- Independent reasoning and useful disagreement, not merely agreement with QWEN.
- Reproducible evaluation with version/model identity, timestamps, rubric, and confidence/limitations.
- Chief retains final authority; the project owner receives the same reports.
- Admission is a reversible, time-limited pilot, subject to security review and documented approval.

**Admission decision:** Pending. GroqCloud is a candidate, not an approved production integration.

## 6. Nightly and weekly review workflows

### Nightly external assessment
- Run only after local reports have passed the security gate.
- Use aggregated and sanitized performance, data-quality, operational-health, and incident summaries.
- Assess evidence quality, anomalies, recurring failure patterns, uncertainty, and follow-up questions.
- Write the returned assessment to the internal review register.
- Send the report to the Chief and project owner.
- No direct changes or operational actions are permitted.

### Weekly Quality Office assessment
- Compare weekly trends and prior recommendations using approved aggregate metrics.
- Review whether previously accepted recommendations produced measurable improvement.
- Independently assess QWEN's sanitized conclusions without accessing QWEN's runtime or audit workspace.
- Record disagreements, evidence, confidence, limitations, and recommended experiments.
- Route recommendations to the Chief; no recommendation is self-executing.

## 7. Incident response

On suspected disclosure or compromise:
1. Block the affected outbound route or credential through the approved containment process.
2. Preserve relevant audit evidence and timestamps.
3. Notify the Chief and project owner promptly.
4. Determine data categories, destination, scope, and potential impact.
5. Rotate exposed credentials where applicable and review access logs.
6. Record corrective actions, owner, due date, and verification evidence.
7. Resume the affected integration only after SIPO review and Chief approval.

## 8. Reporting and records

Maintain an internal, append-only register with:
- Report or incident ID and timestamp.
- Source department/workflow and reviewed period.
- Data classification and security-gate outcome.
- Provider/model/version where applicable.
- Findings, evidence references, uncertainty, and severity.
- Recommendation, responsible owner, due date, and status.
- Chief decision (approve/reject/defer) and decision timestamp.
- Verification result and lessons learned.

Sensitive payloads, secrets, source code, and raw external request bodies must not be copied into the register.

## 9. Authority boundaries

- SIPO may block an unsafe data transfer and raise a security hold.
- SIPO may recommend controls and request evidence; it does not publish trading signals or change strategies.
- The external AI adviser is read-only and advisory.
- QWEN/Ollama remains the fifth-family adviser and current technical-audit participant; this charter does not alter its running audit.
- The Chief is the final organizational approver for changes and exceptions.
- The project owner is entitled to receive all security findings and nightly/weekly external-assessment reports.
- No live trading authority is granted.

## 10. Implementation sequence (non-disruptive)

1. Approve this charter and information-classification rules.
2. Inventory existing data flows and report sources without changing running jobs.
3. Define and test a local allowlist/redaction gateway using synthetic test data only.
4. Review Groq's current free-tier, privacy, retention, ZDR, and API terms.
5. Run a no-secret, synthetic-data pilot; measure quality, cost, rate limits, and failure behavior.
6. Conduct SIPO review and obtain Chief approval before enabling scheduled nightly/weekly assessments.
7. Keep the integration disabled if any security or zero-cost condition cannot be demonstrated.

## 11. Non-interference guarantee

This is a documentation and governance proposal only. It must not stop, restart, reconfigure, or alter the existing QWEN/Ollama audit, GitHub Runner, VPS services, databases, production application, or any ELIA project. Implementation work must be isolated in a separate branch and reviewed before merge.
