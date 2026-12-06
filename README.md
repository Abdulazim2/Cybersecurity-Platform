# AI-Based Industrial Cybersecurity Monitoring Platform

<p align="center">
  <strong>AI-Based Cybersecurity Monitoring and Explainable Anomaly Detection Platform for Industrial Multi-Company Environments</strong>
</p>

<p align="center">
  A graduation project at El Sewedy University of Technology
</p>

---

## About the Project

The **AI-Based Industrial Cybersecurity Monitoring Platform** is a centralized security monitoring solution designed to detect abnormal behavior and potential cyber threats across multiple industrial environments.

The platform aims to leverage Artificial Intelligence and Machine Learning to analyze industrial security data, identify suspicious activities, and help security teams monitor and respond to potential cyber incidents.

It is designed to support multiple companies and factories through centralized monitoring, role-based access control, security analytics, and explainable AI-based predictions.

## Key Objectives

- Monitor cybersecurity activities across industrial environments.
- Detect suspicious behavior and potential cyberattacks.
- Analyze system, network, IoT, and authorization logs.
- Provide centralized monitoring for multiple companies and factories.
- Generate security alerts and historical incident records.
- Improve threat visibility through explainable AI techniques.

## Main Features

- Secure authentication using JWT.
- Role-Based Access Control (RBAC).
- Multi-company and factory management.
- Security dataset uploading and validation.
- CSV and JSON data ingestion.
- Network event monitoring.
- Security notifications and alerts.
- Dashboard statistics and security analytics.
- AI prediction integration architecture.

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

*The machine learning models and their integration are part of the project's planned development workflow.*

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
- CSS

**AI & Machine Learning**
- Python
- Scikit-learn
- XGBoost
- SHAP

**Development Tools**
- Git & GitHub
- Visual Studio Code
- Google Colab

## Running the Backend Tests

Run the test suite from the `backend` folder in PowerShell:

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

The tests never use the real PostgreSQL database. `backend/conftest.py` forces an in-memory SQLite database, blocks any connection to another database engine, and skips local helper scripts such as `test_database.py` and `test_users.py`, which write to the configured database. `backend/pytest.ini` defines where tests are collected.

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