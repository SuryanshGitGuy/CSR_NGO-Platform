# CSRseVikaas

Verified, evidence-backed CSR–NGO Track Record & Trust Platform implementing [ARCHITECTURE_SPEC.md](./ARCHITECTURE_SPEC.md).

## Monorepo Structure

- `docker-compose.yml` — PostgreSQL 16, FastAPI backend, and Vite React frontend
- `backend/` — Python 3.11+ / FastAPI / SQLAlchemy 2.0 / Alembic / Pydantic v2
- `frontend/` — Vite / React / TypeScript / Tailwind CSS

## Quickstart (Docker Compose)

```bash
docker compose up -d postgres
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend python seed.py
docker compose up -d
```

- API Docs: `http://localhost:8000/docs`
- Frontend: `http://localhost:5173`

## Local Development

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python seed.py
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## Demo Credentials

- **Platform Verifier**: `admin@csrsevikaas.in` / `Demo@1234`
- **Verified CSR Company (Aravalli Engineering Ltd)**: `csr@aravalli.example.com` / `Demo@1234`
- **JalDhara Rural Foundation (NGO)**: `ngo@jaldhara.example.org` / `Demo@1234`
- **ShikshaSetu Trust (NGO)**: `ngo@shikshasetu.example.org` / `Demo@1234`
- **GramVikas Collective (NGO, Pending)**: `ngo@gramvikas.example.org` / `Demo@1234`
