# Trade Investigation System

AI-powered multi-agent trade investigation system built with **Google ADK**, **FastAPI**, and **Streamlit**.

## Architecture

```
Client / Email
      ↓
ICGM (Case Management)
      ↓
Entity Extractor → Entity Resolver → Input JSON
      ↓
Orchestrator (Google ADK — Gemini)
      ↓  ↓  ↓
Evidence Collector (3 data sources)
      ↓
Inference Engine (Trade Lifecycle Taxonomy)
      ↓
Output + Email Draft
```

## Quick Start

```bash
cp .env.example .env          # add your GOOGLE_API_KEY
pip install -r requirements.txt

# FastAPI server
python run_api.py             # http://localhost:8000/docs

# Streamlit UI
streamlit run trade_investigation/ui/streamlit_app.py

# Docker Compose (both services)
docker compose up
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/cases` | Submit query (async) |
| `GET` | `/api/v1/cases` | List all cases |
| `GET` | `/api/v1/cases/{id}` | Case details + email draft |
| `POST` | `/api/v1/cases/{id}/review` | Human-in-loop approve/reject |
| `DELETE` | `/api/v1/cases/{id}` | Delete case |
| `GET` | `/api/v1/health` | Health check |

## Tests

```bash
pytest   # runs with coverage — 80% minimum enforced
```

## GKE Deployment (Helm)

```bash
helm upgrade --install trade-investigation helm/trade-investigation/ \
  --namespace trade-investigation \
  --create-namespace \
  --set secrets.googleApiKey=YOUR_KEY \
  --set global.imageRegistry=REGION-docker.pkg.dev/PROJECT/REPO
```

## CI/CD (GitHub Actions)

| Workflow | Trigger | Steps |
|----------|---------|-------|
| `ci.yml` | PR / push to main | Lint → Test (80% coverage) → Docker build → Helm lint |
| `cd.yml` | Push to main / tag | Build & push to Artifact Registry → Helm deploy to GKE |

### Required GitHub Secrets / Variables

| Name | Type | Description |
|------|------|-------------|
| `WIF_PROVIDER` | Secret | Workload Identity Federation provider |
| `WIF_SERVICE_ACCOUNT` | Secret | GCP service account email |
| `GOOGLE_API_KEY` | Secret | Gemini API key |
| `GCP_PROJECT_ID` | Variable | GCP project ID |
| `GCP_REGION` | Variable | e.g. `australia-southeast1` |
| `GKE_CLUSTER` | Variable | GKE cluster name |
| `GKE_ZONE` | Variable | GKE zone |
| `AR_REPO` | Variable | Artifact Registry repo name |
