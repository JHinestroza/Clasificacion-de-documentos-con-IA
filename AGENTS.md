# Project instructions

## Purpose and approved foundation

Institutional PDF/OCR processing with metadata proposals, durable job history and
least privilege. Approved stack: Python/FastAPI, PostgreSQL, RabbitMQ/Celery and
Docker Compose with Linux services. Docker installation, container definitions and
institutional runtime integration remain FINAL, with the following approved exception:
on 2026-11-26 the user approved F008, an isolated Docker/Linux pilot, initially one
synthetic PDF and an overall ceiling of USD 5. Compose passes explicit required
environment variables at runtime; never bake .env/secrets into images.
F002 covers a local backend and verified TLS, not a Linux deployment. The user
reports storage locations are encrypted; final deployment verification is pending.
The user approved React or Vue; F004A adopts React/TypeScript/Vite, with compiled
assets served by the existing FastAPI HTTPS process. Do not introduce an HTTP Vite
server or expose secrets to frontend builds. The user expressly authorized the
existing development CA in Usuario CurrentUser\Root on 2026-11-13; this trust is
installed and verified (identity in docs/react-portal.md). Do not request approval
again for that existing trust or bypass certificate warnings. A different CA,
account/device or machine-wide scope requires a new security decision.
F004B ingestion by folders, its additive schema/resource scopes, exact broker grants
and bounded PDF validation were expressly approved on 2026-11-13. The first fonds
is UFM. Do not request this approval again; implement and verify before merging.
F005 consolidated processing with OpenAI, profiles, additive processing schema,
scoped results/failed actions and exact failed-queue producer grants was approved
by the user's Continuemos on 2026-11-26, following the concrete proposal in
`docs/features/F005-procesamiento-ia-proposal.md`. Do not request that approval again.
Real inference calls and institutional data remain excluded from automated tests.
F010A D04/D05 were approved on 2026-12-01: additive series/context revisions and exact
SELECT/INSERT grants, retaining current document identity. Only the application
superuser may administer series or correct context; these actions are not delegable.
Implement and test migrations only in synthetic databases for this delivery.
Applying F010A to the real database is expressly excluded until separately authorized.
Do not request D04/D05 approval again.
F010B D06.1-D06.6 were approved on 2026-12-01: authorized local read-only bindings,
virtual scopes, bounded navigation and metadata-only previews. Only the application
superuser may manage or explore sources; both actions are not delegable. Implement
and test the additive migration with synthetic origins/databases only. Keep the real
database/configuration unchanged. No import/admission, PDF content reads or AI calls
are authorized by F010B. Do not request D06 approval again.
F008 advances the isolated Linux pilot; F009 remains a proposal. The user supplies a
prepaid API key. NEVER add funds, purchase credit, alter billing or accept a paid
subscription. Ask before every economic action; obtain fresh confirmation for the
concrete pilot before any real API consumption, even within the USD 5 ceiling.
Keep a modular application with separate API and worker processes. Do not build
independent microservices by default.

## Work and Git

- Work by features recorded in `docs/features/`. State scope, exclusions, files,
  risks, acceptance checks, actual results and pending decisions.
- New branches MUST use `feature/<name>` from `develop` until the user changes this
  rule. Keep existing branches. This overrides the default `codex/` prefix.
- Local commits and merges of verified features into `develop` are authorized.
  Do not merge a feature whose required checks remain unverified.
- Publishing code, tags, releases, images, remote Git operations and destructive
  data/volume operations require express authorization.
- Consult new architecture, security, authentication, database, infrastructure or
  scope decisions. Do not request approval again for decisions already approved.

## Code boundaries and checks

- Keep HTTP, use cases and adapters separate. No business logic in controllers.
- Use typing, explicit errors and centralized validated settings. Avoid unnecessary
  abstractions and empty folders. Public interfaces and complex logic need docs.
- Run checks appropriate to the feature. Use synthetic fixtures, never real
  institutional documents or paid services in tests. Report skipped checks honestly.
- Keep requirements, ADRs, operation guides and feature evidence synchronized.

## Security and document semantics

- All application network connections require verified TLS, including Docker
  internal links. Do not disable certificate or hostname verification.
- Keep keys, secrets and runtime data outside Git and image build contexts.
  Operational passwords and future application secrets belong in the ignored
  root `.env`, as explicitly requested by the user. Keep TLS private keys as
  protected files referenced by path; never embed real values in `.env.example`.
  Never log secrets, extracted text, prompts containing documents or raw errors
  that may expose connection strings.
- Disk/volume/backup encryption is required before real sensitive data; TLS and
  filesystem permissions do not prove encryption at rest.
- Enforce permissions in the backend, by action and authorized resource scope.
  The application's superuser is not a database/host administrator.
  F003 local accounts, sessions, schema and audit are implemented and verified
  against local PostgreSQL TLS. Do not request their approval again.
- RabbitMQ local TLS integration and synthetic queue tests are approved before
  Docker. Do not claim the current broker probe is a Windows Celery worker.
- Create Windows files under the real operator account (Usuario), never Codex
  sandbox accounts. Check effective identity and owner. Do not grant broad access
  to private files or change ownership of unrelated user data.
- Files physically move from input/processing to success/failed, using a recoverable
  design that preserves content and history. Movement is not implemented in F002.
- `success` means metadata processing completed, without routine human approval.
- Duplicate ingestion codes are logged and skipped. An authorized retry is another
  attempt for the same document.
- Removing a failed item removes it from requeue eligibility, not the PDF or audit.
  Preserve actor, time and reason. Failures can leave partial technical artifacts;
  never publish them as valid completed metadata.

## References

- `docs/requirements.md`: accepted requirements and future features.
- `docs/open-questions.md`: unresolved decisions.
- `docs/decisions/`: approved and proposed ADRs, clearly distinguished.
- `docs/features/`: scope and evidence for each delivery.
- `docs/development.md`: local execution and verification when available.
