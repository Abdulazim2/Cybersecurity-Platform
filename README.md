# AI-Based Industrial Cybersecurity Monitoring Platform

<p align="center">
  <strong>AI-Based Cybersecurity Monitoring and Explainable Anomaly Detection Platform for Industrial Environments</strong>
</p>

<p align="center">
  A graduation project at El Sewedy University of Technology
</p>

---

## About the Project

The **AI-Based Industrial Cybersecurity Monitoring Platform** is a centralized security monitoring solution designed to detect abnormal behavior and potential cyber threats across multiple industrial environments.

The platform aims to leverage Artificial Intelligence and Machine Learning to analyze industrial security data, identify suspicious activities, and help security teams monitor and respond to potential cyber incidents.

It serves one company and any number of factories through centralized monitoring, role-based access control, security analytics, and explainable AI-based predictions.

## Key Objectives

- Monitor cybersecurity activities across industrial environments.
- Detect suspicious behavior and potential cyberattacks.
- Analyze system, network, IoT, and authorization logs.
- Provide centralized monitoring for one company and its factories.
- Generate security alerts and historical incident records.
- Improve threat visibility through explainable AI techniques.

## Main Features

- Secure authentication using JWT (Argon2 password hashing).
- Login brute-force protection and automatic sign-out on expired sessions.
- Role-Based Access Control (RBAC): Super Admin, Admin and Security Analyst.
- Factory management, with no limit on the number of factories.
- Security dataset uploading and validation.
- CSV and JSON data ingestion.
- Network event monitoring.
- Security notifications and alerts.
- Alert triage (open, acknowledged, resolved, false positive) with an audit
  trail and exportable analyst feedback for model retraining.
- Risk score per event, per factory and overall, combining all detection models.
- Readable model explanations (SHAP contributions) for every prediction.
- Factory comparison: detections against the previous period, daily trend,
  detection rate, false-positive rate and mean time to close alerts.
- Pseudonymization of IP addresses and usernames on upload (Law No. 151/2020).
- Live factory connections: a collector inside each factory sends its logs
  over outbound HTTPS every few seconds; data is analysed as it arrives.
- Dashboard statistics and security analytics.
- Factory sensor ingestion with per-sensor tokens.
- Pluggable ML model adapter, ready for the trained model.

## Supported Security Datasets

The platform is designed to process four main categories of industrial security data:

| Dataset | Description |
|---|---|
| System Logs | Operating system and application activities |
| Traffic Logs | Network traffic and communication events |
| IoT Behaviour Logs | Industrial IoT device activities |
| Authorization Logs | Authentication and access-control activities |

## AI & Machine Learning

The proposed AI pipeline includes:

- Random Forest
- XGBoost
- Explainable AI using SHAP

The intended classification categories are:

- Normal
- Suspicious
- Attack

The backend is ready for the trained model: the ML team plugs it in with one
adapter file and one setting, with no route, database or frontend change.
See [docs/ML_INTEGRATION.md](docs/ML_INTEGRATION.md).

## Technology Stack

**Backend**
- Python
- FastAPI
- SQLAlchemy
- PostgreSQL
- JWT Authentication
- Pytest

**Frontend**
- React
- TypeScript
- Vite
- Tailwind CSS
- Recharts

**AI & Machine Learning**
- Python
- Scikit-learn
- XGBoost
- SHAP

**Development Tools**
- Git & GitHub
- Visual Studio Code
- Google Colab

## Getting Started

### Requirements

- Python 3.14
- PostgreSQL
- Node.js (current LTS)

### Backend

From the `backend` folder in PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -c constraints.txt
python -m pip install -r requirements-dev.txt -c constraints.txt
Copy-Item .env.example .env
```

Edit `backend/.env`: set `DATABASE_URL` and a random `SECRET_KEY` of at
least 32 characters:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Create the database schema and start the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

The API runs at `http://127.0.0.1:8000`; interactive docs are at `/docs`.

### Frontend

From the `frontend` folder:

```powershell
npm ci
Copy-Item .env.example .env
npm run dev
```

The dashboard runs at `http://localhost:5173`. `VITE_API_URL` in
`frontend/.env` points to the backend.

## Configuration

Backend settings are read from `backend/.env` and validated at startup
(`backend/app/core/config.py`). The API refuses to start with a missing or
weak setting.

| Setting | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | required | PostgreSQL connection string |
| `SECRET_KEY` | required | JWT signing key, at least 32 characters |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token lifetime (1–1440) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins, comma-separated; `*` is rejected |
| `ENABLE_API_DOCS` | `true` | Set `false` in production to hide `/docs`, `/redoc`, `/openapi.json` |
| `LOGIN_MAX_FAILED_ATTEMPTS` | `5` | Failed logins before a temporary lock |
| `LOGIN_LOCKOUT_SECONDS` | `900` | Lock and counting window, in seconds |
| `ML_MODEL_ADAPTER` | empty | Trained model adapter, e.g. `app.ml.adapters.indushield_adapter:create_adapter` |
| `PSEUDONYMIZATION_KEY` | empty (off) | Key for pseudonymizing IP addresses and usernames on upload; at least 32 characters, different from `SECRET_KEY`, never changed once data exists |

## Connecting Factories (Live Data)

Instead of uploading files, each factory can send its logs live:

```
Factory network                       INDUSHIELD
logs -> collector  --- HTTPS, outbound only --->  check -> pseudonymize -> store -> analyse -> alerts
```

1. **Connections -> Connect a factory**: choose the factory and the kind of
   data (traffic, IoT, system or authorization logs). The token is shown
   once; the platform keeps only its hash.
2. Download `indushield_collector.py` (one file, Python 3.10+, standard
   library only) to a machine next to the logs.
3. Start it with the commands shown on the page, for example:

   ```powershell
   $env:INDUSHIELD_TOKEN = "isk_..."
   python indushield_collector.py --url https://platform.example.com --file C:\logs	raffic.csv
   ```

The collector follows the log file (CSV with a header, or JSON lines),
sends new records in batches, keeps unsent records in a spool file while
the platform is unreachable, sets aside invalid lines in a
`.rejected.jsonl` file, and survives log rotation. The token comes from an
environment variable (never the command line), and it is never sent over
plain HTTP except to the local machine.

On the platform: at most 500 records and 1 MB per batch, 60 batches a
minute per connection, the same validation as file uploads, and the
factory and data type always come from the token. Batches are
grouped into one dataset per connection per hour. When an ML model is
configured, new records are analysed in the background. Each connection
can get a new token or be disabled on its own.

## Security Controls

- **Authentication:** Argon2 password hashing; short-lived HS256 JWTs that
  must carry `exp` and `sub`; inactive accounts are rejected on every request.
- **Brute-force protection:** a client IP and login name pair is locked
  (HTTP 429 with `Retry-After`) after repeated failures. Unknown accounts
  cost the same time as real ones, so response timing does not reveal
  which accounts exist. The counter is kept in process memory; use a shared
  store such as Redis when running several API workers.
- **Authorization:** role checks on every route, and factory
  IDs always come from trusted database rows, never from the request.
- **Sensors:** random per-sensor tokens, stored only as SHA-256 hashes and
  compared in constant time.
- **HTTP hardening:** strict CSP, `nosniff`, `X-Frame-Options: DENY`,
  `no-referrer`, `Cache-Control: no-store` on API responses, HSTS over
  HTTPS, and a CORS allow-list.
- **ML safety:** model output is validated against a strict contract before
  anything is stored, and model errors never leak internal details.
- **Data protection (Law No. 151/2020):** with `PSEUDONYMIZATION_KEY` set,
  IP addresses and usernames in uploaded datasets (and IP addresses inside
  system log messages) are replaced by HMAC-SHA256 tokens before storage.
  Tokens are stable, so events still correlate, and
  cannot be reversed. The company's database id is part of every token, so
  it must never be renumbered; admins can compute the token of a
  known value to search for it.
- **Alert accountability:** every alert decision is stored with its author,
  time and reason; dismissing or reopening requires a note.
- **CSV exports** neutralize spreadsheet formula injection.

## Running the Backend Tests

Run the test suite from the `backend` folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The tests never use the real PostgreSQL database. `backend/conftest.py` forces an in-memory SQLite database, blocks any connection to another database engine, and skips local helper scripts such as `test_database.py` and `test_users.py`, which write to the configured database. `backend/pytest.ini` defines where tests are collected.

## Checking the Frontend

From the `frontend` folder:

```powershell
npm run lint
npm run build
```

## Project Structure

```
backend/
  app/
    api/        REST routes (auth, users, factories, sensors,
                data upload, network events, predictions, ML, dashboard)
    core/       settings, security, RBAC dependencies, login rate limiter
    ml/         ML model adapters (plug the trained model in here)
    models/     SQLAlchemy models
    schemas/    Pydantic request/response schemas
    services/   ingestion, inference, predictions, notifications
  alembic/      database migrations
frontend/
  src/
    pages/      one component per dashboard page
    components/ sidebar, notifications menu, global search
    services/   API client (token handling, session expiry)
docs/
  ML_INTEGRATION.md   guide for the ML team
```

## Project Architecture

The platform follows a modular architecture:

1. **Data Collection:** Receives industrial security datasets.
2. **Data Processing:** Validates, normalizes, and prepares uploaded data.
3. **Backend API:** Handles authentication, authorization, data management, and business logic.
4. **AI Detection Engine:** Processes security data and generates predictions.
5. **Dashboard:** Presents monitoring information, statistics, predictions, and alerts.

## Project Team

Developed by the Cybersecurity Engineering team at El Sewedy University of Technology.

| # | Team Member |
|---|---|
| 1 | Mustafa Sayed Ibrahim |
| 2 | Abdulazim Alaa Abdulazim |
| 3 | Menna Allah Eid Abdelrahman |
| 4 | Shaimaa Sayed Farag |
| 5 | Rania Hesham Soliman |
| 6 | Eman Hesham Soliman |
| 7 | Fatma Youssef Khodary |
| 8 | Sara Salah Hassan Omran |

## Project Supervisor

**Dr. Ayman Elsayed Elsayed**

Department of Cybersecurity  
El Sewedy University of Technology

## Academic Information

- **University:** El Sewedy University of Technology
- **Faculty:** Faculty of Engineering Technology
- **Program:** Engineering Technology – Cybersecurity
- **Academic Year:** 2026–2027
- **Project Type:** Graduation Project

---

<p align="center">
  <strong>Building smarter and more secure industrial environments through Artificial Intelligence.</strong>
</p>