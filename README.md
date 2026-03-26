# Trade Investigation System

AI-powered Middle Office trade dispute investigation system built with **LangGraph**, **MCP**, **Google Vertex AI (Gemini 1.5 Pro)**, **FastAPI**, and **Streamlit** — deployed on **GKE** with **Helm** and **GitHub Actions**.

## Architecture

```
Client Email
     ↓
[Streamlit ICGM Chatbot UI]
     ↓ POST /api/investigate
[FastAPI Backend]
     ↓
[LangGraph Multi-Agent Pipeline]
  1. Orchestrator      ← creates case, classifies dispute, plans investigation
  2. Entity Extractor  ← extracts trade_id, counterparty, instrument, dates
  3. Entity Resolver   ← resolves via MCP tools (lookup_trade, lookup_counterparty)
  4. Human Review*     ← HITL interrupt if resolution confidence < 70%
  5. Evidence Collector← gathers lifecycle events, settlement status, positions via MCP
  6. Inference Engine  ← root cause analysis using Gemini 1.5 Pro
  7. Output Generator  ← markdown investigation report
     ↓
[MCP Server — 8 Trade Data Tools]
  lookup_trade | get_trade_lifecycle_events | check_settlement_status
  lookup_counterparty | search_trades_by_criteria | get_position_data
  classify_dispute_type | generate_case_reference
```

## Project Structure

```
baijupy/
├── backend/                    # FastAPI service + LangGraph agents
│   ├── Dockerfile
│   ├── main.py                 # REST API endpoints
│   └── src/trade_investigator/
│       ├── graph.py            # LangGraph StateGraph
│       ├── state.py            # TradeInvestigationState
│       ├── nodes/              # 7 agent nodes
│       └── mcp_server/         # MCP server with 8 trade tools
├── frontend/                   # Streamlit ICGM chatbot UI
│   ├── Dockerfile
│   └── app.py
├── data/
│   ├── trade_taxonomy.json     # Trade lifecycle taxonomy
│   └── sample_emails/          # Sample dispute emails for testing
├── helm/trade-investigator/    # Helm chart for GKE deployment
└── .github/workflows/          # CI (lint/test) + CD (build/deploy)
```

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- Google Cloud project with Vertex AI enabled
- `gcloud auth application-default login`

### Run backend

```bash
pip install -r backend/requirements.txt
export GOOGLE_CLOUD_PROJECT=your-project-id
cd backend
uvicorn main:app --reload --port 8000
```

### Run frontend

```bash
pip install -r frontend/requirements.txt
export BACKEND_URL=http://localhost:8000
streamlit run frontend/app.py
```

Open http://localhost:8501 — paste a sample email from `data/sample_emails/` and click **Start Investigation**.

### Test MCP server standalone

```bash
cd backend
PYTHONPATH=src python -m trade_investigator.mcp_server.server
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/investigate` | Start new investigation |
| `GET` | `/api/cases/{id}` | Get case status and report |
| `POST` | `/api/cases/{id}/review` | Submit HITL feedback |
| `GET` | `/api/cases` | List all cases |
| `GET` | `/health` | Health check |

## Deploy to GKE

### 1. Build and push images

```bash
docker build -t gcr.io/$PROJECT_ID/trade-backend:v1 ./backend
docker build -t gcr.io/$PROJECT_ID/trade-frontend:v1 ./frontend
docker push gcr.io/$PROJECT_ID/trade-backend:v1
docker push gcr.io/$PROJECT_ID/trade-frontend:v1
```

### 2. Configure values

Edit `helm/trade-investigator/values.yaml`:
- Set `backend.image.repository` to your GCR path
- Set `backend.env.GOOGLE_CLOUD_PROJECT`
- Set `backend.serviceAccount.gcpServiceAccount`
- Set `ingress.host`

### 3. Deploy with Helm

```bash
helm upgrade --install trade-investigator ./helm/trade-investigator \
  -f helm/trade-investigator/values.yaml \
  -f helm/trade-investigator/values-prod.yaml \
  --set backend.image.tag=v1 \
  --set frontend.image.tag=v1
```

## CI/CD (GitHub Actions)

| Workflow | Trigger | Actions |
|----------|---------|---------|
| `ci.yaml` | PR / push to main | Lint (ruff), tests, Docker build dry-run, Helm lint |
| `cd.yaml` | Push to main | Build and push images to GCR, Helm deploy to GKE |

### Required GitHub Secrets

| Secret | Description |
|--------|-------------|
| `GCP_PROJECT_ID` | Google Cloud project ID |
| `GKE_CLUSTER_NAME` | GKE cluster name |
| `GKE_CLUSTER_ZONE` | GKE cluster zone (e.g. `us-central1-a`) |
| `WORKLOAD_IDENTITY_PROVIDER` | WIF provider for keyless auth |
| `GCP_SERVICE_ACCOUNT` | GCP service account email |

## MCP Tools

The MCP server provides realistic mock financial data with 8 tools:

1. **`lookup_trade`** — Trade details by ID
2. **`get_trade_lifecycle_events`** — Full event history
3. **`check_settlement_status`** — Settlement status + fail reason
4. **`lookup_counterparty`** — LEI, BIC, legal name
5. **`search_trades_by_criteria`** — Filter by date, counterparty, instrument, status
6. **`get_position_data`** — Account/currency positions
7. **`classify_dispute_type`** — Auto-classify dispute category
8. **`generate_case_reference`** — Create CASE-YYYY-NNNNN reference
