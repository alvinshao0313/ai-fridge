# AI Fridge API

Python 3.11+.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=sqlite:///./ai_fridge.db
alembic upgrade head
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs

Docker: from repository root, run `cp .env.example .env` then `docker compose up --build`.

**Security:** V0.1 does not yet enforce authenticated household membership. Do not expose this API publicly or store real household data until authentication and authorization are implemented.
