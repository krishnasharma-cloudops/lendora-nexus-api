# Lendora Nexus — Digital Lending API

## Azure VM Deployment Guide (FastAPI, without containers)

A Python REST API for a fictional digital lending company. It supports customer registration, loan submissions, status tracking, simulated document reference attachment/verification and operations review. All applicants are fictional. No real document files, payments, credit scoring or real financial decisions. The shared demo token is a lab control, not production authentication/RBAC.

**Deploy the [database](https://github.com/krishnasharma-cloudops/lendora-nexus-database) first.** Continue to the [dashboard](https://github.com/krishnasharma-cloudops/lendora-nexus-dashboard) when the API is healthy. Links resolve after publishing.

## 1. Create backend VM and configure NSG

Create `vm-lendora-backend` in the backend subnet (example 10.0.2.0/24) using supported Ubuntu LTS (24.04 is suitable), SSH key authentication, 2 vCPU/4 GiB as a lab example. Use private IP, no public API port. Provide approved outbound access for package installation. Configure inbound TCP 8000 only from the actual frontend VM private IP /32. Add a higher-numbered deny rule for other 8000 traffic to override default VNet allow rules as required. Permit TCP 22 only from the approved admin path (Bastion or restricted frontend jump host). Database access is TCP 5432 from backend to authorized private database endpoint. Do not expose this demo to the internet.

## 2. Connect to Azure VM

Use Bastion or a restricted frontend jump host:

```bash
ssh -J azureuser@YOUR_FRONTEND_PUBLIC_IP azureuser@YOUR_BACKEND_PRIVATE_IP
hostname
```

The frontend host must already exist if used as a jump host. Do not copy private keys onto it. Bastion is preferable for private production-like access.

## 3. Install Python and tools

```bash
sudo apt update
sudo apt install -y python3 python3-pip python3-venv git curl ca-certificates postgresql-client
python3 --version
```

Use the supported Python supplied by Ubuntu LTS (3.12+ recommended). Do not force an unsupported system Python upgrade.

## 4. Clone the backend repository

```bash
git clone https://github.com/krishnasharma-cloudops/lendora-nexus-api.git
cd lendora-nexus-api
ls -la
```

`main.py` contains FastAPI endpoints and storage adapter. `demo/` mirrors the database schema and seed for local SQLite only; Azure PostgreSQL is initialized separately. `requirements.txt` lists dependencies. `tests/` checks the workflow. `.env.example` is only a template.

## 5. Configure the database and token

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Replace the database URI and demo token placeholders:

```text
DATABASE_URL=postgresql://lendora_app:ENCODED_PASSWORD@YOUR_SERVER.postgres.database.azure.com:5432/lendora?sslmode=verify-full&sslrootcert=/etc/ssl/certs/ca-certificates.crt
DEMO_TOKEN=YOUR_UNIQUE_RANDOM_TOKEN
```

Use a certificate-matching hostname and trusted CA. Generate a random token using `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`. URL-encode the DB password without storing it in shell history:

```bash
python3 -c 'from getpass import getpass; from urllib.parse import quote; print(quote(getpass("Database password: "), safe=""))'
```

Paste the result into the URI privately. `.env` is not automatically read by main.py. For foreground testing load it in the shell using the command in Step 7; for systemd use EnvironmentFile. Never commit it. Do not place secrets in the frontend bundle or in logs. For real systems prefer Key Vault, managed identity and real authorization controls.

## 6. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

Use a virtual environment, not `--break-system-packages`. The local environment used FastAPI/Uvicorn versions in requirements.txt; full dependency installation and psycopg connectivity need verification on your VM.

## 7. Start the service and test

### Option A — foreground

The `.env` file is a shell-compatible assignment file; quote the URI when exporting to avoid interpreting `&` as a shell operator. The following reads key/value pairs as data, without sourcing or executing the file:

```bash
while IFS='=' read -r key value; do
  case "$key" in DATABASE_URL|DEMO_TOKEN) export "$key=$value";; esac
done < .env
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

In a second authorized SSH session:

```bash
curl -f http://127.0.0.1:8000/health/live
curl -f http://127.0.0.1:8000/health
```

Expected: `{"status":"alive"}` and readiness `{"status":"ready","mode":"postgresql"}`. For local mode without DATABASE_URL, readiness reports `sqlite-demo`. For protected requests use your token entered silently:

```bash
read -rsp 'Demo token: ' DEMO_TOKEN; echo
curl -f -H "X-Demo-Token: $DEMO_TOKEN" http://127.0.0.1:8000/api/dashboard/summary
unset DEMO_TOKEN
```

Fresh seed: 24 applications, 24 customers, 7,090,000 INR total. Never paste tokens into public issue trackers or shell command history.

### Option B — persistent Linux systemd service

Stop foreground Uvicorn with Ctrl+C. On a fresh dedicated VM:

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin lendora
sudo mkdir -p /opt/lendora-api
sudo cp main.py requirements.txt /opt/lendora-api/
sudo cp -r demo /opt/lendora-api/
sudo python3 -m venv /opt/lendora-api/.venv
sudo /opt/lendora-api/.venv/bin/pip install -r /opt/lendora-api/requirements.txt
sudo install -o root -g root -m 600 .env /etc/lendora-api.env
sudo install -m 644 deploy/lendora-api.service /etc/systemd/system/lendora-api.service
sudo systemctl daemon-reload
sudo systemctl enable --now lendora-api
sudo systemctl status lendora-api --no-pager
```

If the user or directory already exists, inspect it instead of recreating blindly. The service expects PostgreSQL mode; local SQLite uses the foreground loopback instructions. Systemd reads the env file as assignments. The unprivileged service can read code but not modify it. Review logs: `sudo journalctl -u lendora-api -n 50 --no-pager`.

## 8. Verify API and private connectivity

From the frontend VM:

```bash
curl -f http://YOUR_BACKEND_PRIVATE_IP:8000/health
```

Open Swagger on your laptop via SSH tunnel (private backend):

```bash
ssh -N -L 8000:127.0.0.1:8000 -J azureuser@YOUR_FRONTEND_PUBLIC_IP azureuser@YOUR_BACKEND_PRIVATE_IP
```

Browse http://127.0.0.1:8000/docs. Protected endpoints need the X-Demo-Token header.

| Endpoint | Method | Purpose |
|---|---|---|
| `/health/live` | GET | Process liveness |
| `/health` | GET | Database readiness |
| `/api/dashboard/summary` | GET | Loan totals and counts |
| `/api/customers` | GET / POST | Fictional customers / registration |
| `/api/loans` | GET / POST | List and submit applications |
| `/api/loans/{loan_id}` | GET | Application, documents and audit events |
| `/api/loans/{loan_id}/documents` | POST | Add synthetic document reference |
| `/api/loans/{loan_id}/documents/{kind}/verify` | POST | Simulate document verification |
| `/api/loans/{loan_id}/status` | POST | Review, approve or reject |

Submitted → Under Review → Approved/Rejected. Approval requires three verified synthetic document references. Final decisions are immutable in this demo. No actual documents are accepted. Continue to frontend deployment after health succeeds.

## 9. Troubleshooting and updates

| Symptom | Check |
|---|---|
| 503 | DATABASE_URL, schema, DNS, TLS and DB permissions |
| 401 | Demo token header; do not use default token in Azure |
| 409 | Invalid status transition, duplicate customer or unverified documents |
| Timeout | NSG, private route, Uvicorn bind and TCP 8000 |
| Port already in use | `ss -lntp` and existing service identity |
| Service startup fails | `journalctl -u lendora-api` and dependency install |

For a dedicated lab update, `git pull --ff-only`, review changes, back up the database, copy updated code into `/opt/lendora-api`, install updated dependencies into its venv, restart the service and verify health. Do not run destructive migrations or replace secrets blindly. For real deployment use immutable artifacts and rollback. Local integration tests exercise SQLite; Azure PostgreSQL, live deployment and full security controls require validation.

## Cloud architecture and DevSecOps
See the [design and interview notes](https://github.com/krishnasharma-cloudops/lendora-nexus-api/blob/main/docs/ARCHITECTURE-AND-DEVSECOPS.md) (available after publishing). Included CI is build/test only; no automatic Azure deployment.
