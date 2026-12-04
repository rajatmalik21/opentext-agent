# OpenText Enterprise Assistant

A small, citation-led MVP that lets a user ask natural-language questions about a bounded set of public OpenText product and API documentation. The application retrieves relevant indexed content, asks an LLM to formulate an answer, and returns source citations. When the indexed evidence does not support a detail, the expected behaviour is to say so rather than invent it.

> **Status:** MVP / architecture demonstrator. This is not a production-ready enterprise assistant and does not connect to authenticated OpenText customer-support content.

## 1. What it demonstrates

- A browser-based question-and-answer experience.
- A same-origin HTTP API (`POST /ask`).
- A modular ingestion path for public OpenText Developer Portal content.
- Text normalisation, chunking and a SQLite-backed index.
- BM25 lexical retrieval.
- Claude-backed answer generation through a model abstraction.
- Source citations and an abstention path for unsupported details.
- Basic request validation, optional shared API-key protection, process-local rate limiting, and health/readiness endpoints.
- A test deployment on Azure Container Apps using an image stored in Azure Container Registry.

## 2. High-level architecture

```text
User
  |
  v
Browser UI
  |
  | POST /ask
  v
HTTP API
  |-- request validation
  |-- optional X-API-Key check
  |-- process-local rate limiter
  |
  v
Agent / orchestration
  |                         ^
  | retrieve                | answer generation
  v                         |
BM25 retrieval ----------> Claude
  |
  v
SQLite index
  ^
  |
Ingestion pipeline
  |
Public OpenText Developer Portal
  |
fetch -> normalise -> chunk -> index
```

The browser calls the same-origin `/ask` endpoint. The ingestion pipeline is separate from the interactive request path.

## 3. Current data scope

The indexed corpus is deliberately small and is not a complete representation of OpenText documentation.

A recorded Developer Portal ingestion run reported:
- 50 pages fetched
- 250 items seen
- 9 rejected
- 236 duplicates
- 5 inserted
- 0 errors
- crawl incomplete because the configured maximum page count was reached

The resulting recorded index contained 15 chunks/records: 10 synthetic fixture entries and 5 live public-document entries. The live entries covered Content Management, OpenText Content Cloud, OpenText Extended ECM and OpenText Service Management.

A subsequent ingestion run reported no new inserts and the same incomplete-crawl condition. These figures describe that recorded test run, not a guarantee about a fresh deployment.

### Explicitly out of scope

- Authenticated `my.opentext.com` customer-support content.
- Private customer documentation, tenant content or customer-specific records.
- Full-corpus OpenText product coverage.
- A claim that the Developer Portal crawl is exhaustive.

The authenticated support portal was not available to the unauthenticated automated search used during development. Do not bypass access controls or use browser cookies as a substitute for an approved integration. Use an approved API, export or delegated access path if that content is later required.

## 4. Technology and design choices

| Area | Current MVP choice |
|---|---|
| User experience | Browser UI |
| Service interface | Same-origin HTTP API |
| Retrieval | SQLite-backed BM25 lexical search |
| Answer generation | Claude through a model/provider abstraction |
| Ingestion | Public Developer Portal client plus fixture ingestion |
| Content processing | Normalisation and chunking |
| Persistence | SQLite database |
| Deployment | Docker image in Azure Container Registry; Azure Container Apps test app |
| Controls | Request-size/validation checks, optional shared API key, in-memory rate limiter |
| Operations | `/healthz` and `/readyz` |

BM25 was retained as a transparent lexical baseline. An experimental hashing-vector approach did not establish a meaningful improvement and is not equivalent to a trained semantic embedding model. Proper embedding and hybrid-retrieval evaluation remains future work.

## 5. Local development

The following commands reflect the project CLI interface. Run from the repository root.

```bash
# Install the project dependencies using the repository's dependency instructions.
# Set the source path for a source checkout:
export PYTHONPATH=src

# Inspect the local index
python -m ota.cli --db data/index.db stats

# Ingest the synthetic fixtures
python -m ota.cli --db data/index.db ingest --source fixtures --fixtures-dir fixtures

# Search the index
python -m ota.cli --db data/index.db search "Content Server server information" --mode bm25

# Exercise the extractive path without a live model
python -m ota.cli --db data/index.db ask "What does the server information endpoint do?" --model extractive --json

# Ingest a bounded set of public Developer Portal documentation
python -m ota.cli --db data/index.db ingest --source developer-docs

# Start the API/UI service
python -m ota.cli serve --host 0.0.0.0 --port 8080
```

If the CLI in the checked-out commit uses a different option order or defaults, treat `python -m ota.cli --help` and the subcommand help as authoritative. In the deployed container, the source path used in the recorded run was `/app/src`.

## 6. HTTP interface

| Method | Path | Purpose |
|---|---|---|
| GET | `/` or `/index.html` | Browser UI |
| GET | `/healthz` | Process health |
| GET | `/readyz` | Readiness check |
| POST | `/ask` | Ask a question |

Example request:

```bash
curl -sS -X POST "$APP_URL/ask" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $OTA_API_KEY" \
  -d '{"question":"Which OpenText products are represented in the indexed documentation?"}'
```

The `X-API-Key` header is only required when the optional shared API key is configured. Never commit secrets or paste them into issue trackers or presentation material.

The response contract includes fields such as `request_id`, `status`, `answer`, `reason`, `citations`, `warnings`, `usage`, `tool_calls`, `sources_retrieved`, `latency_ms` and `model`. Exact optional fields may vary by response path.

Known response behaviours:
- `200`: answer/abstention returned.
- `401`/`403`: authentication failure when the shared key is enabled (confirm the exact status in the deployed revision).
- `429`: rate limit exceeded.
- `502`: upstream agent/model/provider failure.

## 7. Azure test deployment

The recorded test deployment used:
- Resource group: `rg-optentext-agent-clean`
- Azure Container App: `opentext-agent-v2`
- Azure Container Registry: `opentextagentclean`
- Region: `eastus`
- Container target port: `8080`
- External ingress: enabled
- Container image tag at the recorded checkpoint: `9e84919`

Recorded test URL:

`https://opentext-agent-v2.kindplant-30b3e825.eastus.azurecontainerapps.io`

**Important:** Azure resources, image tags, revisions, secrets and URLs can change. Verify the current resource state before using this runbook. The stable app `opentext-agent-app` is out of scope. The runbook must only target the isolated test app `opentext-agent-v2`.

See [`notebooks/azure-end-to-end-deployment.ipynb`](notebooks/azure-end-to-end-deployment.ipynb) for a repeatable deployment checklist and command templates. The notebook is a runbook, not an automated deployment guarantee. Review each command and confirm the target subscription/resource group before execution.

## 8. Security, reliability and production gaps

The MVP has important constraints:

- The optional shared API key is not SSO, OAuth, user identity or tenant-aware authorization.
- The rate limiter is process-local and global, not per-user or distributed. Its recorded limits were 5 requests/hour and 10 requests/day. A process restart resets its in-memory state.
- SQLite stored on a container's writable filesystem is not durable across replacement/revision/rescheduling. Re-ingestion may be required after deployment.
- The live Developer Portal crawl is partial and bounded.
- There is no document-level entitlement filtering for customer-specific content.
- There is no demonstrated production-grade monitoring, audit pipeline, disaster recovery or multi-region resilience.
- Live-model quality evaluation is limited; a successful smoke test is not a benchmark.
- A browser 502 was observed during exploratory testing; the root cause was not established. It should not be represented as resolved merely because a later direct API smoke test succeeded.
- Terraform and the separate GitHub deployment workflow were not the deployment path used for the recorded Azure test deployment and remain unvalidated for this environment.

## 9. Suggested next steps

1. Secure an approved content integration and define content ownership/refresh SLAs.
2. Move the index to durable managed storage and make ingestion repeatable/idempotent.
3. Introduce enterprise identity, RBAC and document-level authorization before retrieval.
4. Replace process-local limits with distributed, identity-aware quotas.
5. Build an evaluation set covering relevance, groundedness, citation accuracy, abstention, prompt injection and regression.
6. Add structured telemetry, dashboards, audit controls, alerting and operational runbooks.
7. Complete threat modelling, privacy review, resilience testing and a controlled pilot.

## 10. Demo guidance

Use a sequence that proves both capability and restraint:

1. Ask which OpenText product areas are represented in the indexed documentation.
2. Ask what `GET /v1/serverinfo` does and inspect its citation.
3. Ask which exact fields the endpoint returns. The indexed entry did not specify the fields; the assistant should make that limitation clear.

The third question is important: a credible enterprise assistant must distinguish between what a source says and what it does not say.

## 11. Version and evidence notes

- **V1** refers to the original fixture-led local prototype described in the original project README and design notes.
- **V2** refers to the later browser/API + partial public Developer Portal ingestion + live Claude + Azure test deployment state described in the project work.
- “Verified” means observed in the recorded development/test session, not independently re-run by this document.
- See [`docs/VERSION_HISTORY.md`](docs/VERSION_HISTORY.md), [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md) and [`docs/INTERVIEW_PREPARATION.md`](docs/INTERVIEW_PREPARATION.md).
