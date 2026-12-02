# EquityResearch AI

Agentic equity research app: FastAPI + LangGraph/DeepAgents backend, RAG on Qdrant, Postgres, React frontend (coming).

## Quickstart

```bash
cp .env.example .env          # add LLM_API_KEY / TAVILY_API_KEY
docker compose up -d          # postgres + qdrant
uv sync
uv run cli.py db upgrade      # run migrations
uv run cli.py vector init     # create qdrant collection
uv run uvicorn equityresearch.api.app:app --reload
uv run pytest
```

`uv run cli.py --help` lists all CLI commands.

### Frontend

```bash
cd frontend && npm install && npm run dev   # http://localhost:5173, proxies /api → :8000
```

Frontend build using React + TypeScript

See `frontend/README.md`.
