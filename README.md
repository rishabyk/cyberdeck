# Cyberdeck

A lightweight FastAPI + SQLite diary app with a public read-only view and a locally restricted, PIN-protected editor.

## Setup

1. Create and activate a Python virtual environment:
   ```bash
   python3 -m venv backend/venv
   source backend/venv/bin/activate
   pip install -r backend/requirements.txt
   ```

2. Configure your local secrets (never commit `backend/secrets_config.py`):
   ```bash
   cp backend/secrets_config.example.py backend/secrets_config.py
   ```
   Edit `backend/secrets_config.py` and set your 8-digit `EDITOR_PIN`. Alternatively, set `CYBERDECK_EDITOR_PIN` in the environment.

3. Run the server locally:
   ```bash
   cd backend
   uvicorn main:app --host 127.0.0.1 --port 8001
   ```
