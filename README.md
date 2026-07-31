# Agent WAF — A Production-Ready Security Gateway for AI Agents

> Every tool call an AI agent makes is a privileged action. Agent WAF makes sure none of them happen unchecked.

---

## 🎯 The Problem

AI agents built on OpenAI-style function calling can misbehave: a hallucinated argument drops a table instead of querying it, a prompt-injected instruction exfiltrates a secret over email, a compromised agent calls an API outside its department's remit, or a runaway loop hammers a downstream system past its rate limit. None of this requires malicious intent from the agent's author — it only requires that the tool-calling surface be trusted by default.

**Agent WAF removes that default trust.** It sits between the AI agent (or LLM orchestrator) and real external tools — databases, filesystems, REST APIs, email, CRM, Slack, GitHub, AWS — and subjects every single call to authentication, validation, policy, permission, rate-limit, sequence, and risk checks before any action executes.

---

## 📐 Application Architecture & Diagram

### Request Pipeline Diagram

```mermaid
flowchart TD
    Client["AI Agent / LLM Client"] -->|"POST /api/v1/execute"| Gateway["Agent WAF Gateway"]

    subgraph WAF["Agent WAF Pipeline"]
        direction TB
        Auth["1. Authentication\n(JWT / API Key)"] --> Scope["2. Scope & Permission Check\n(Default-Deny + Dept Blocklists)"]
        Scope --> RateLimit["3. Rate Limiting\n(Redis Sliding-Window)"]
        RateLimit --> Validation["4. Multi-Vector Validation\n(SQLi, Prompt Injection, Command, XSS, Traversal)"]
        Validation --> Sequence["5. Sequence Enforcement\n(Stateful Step Ordering)"]
        Sequence --> Risk["6. Risk Analyzer\n(0-100 Score Calculation)"]
        Risk --> Decision["7. Decision Engine\n(Allow <30 | Confirm 30-60 | Block >=60)"]
        Decision --> Audit["8. Audit & Broadcast\n(PostgreSQL + Redis + WebSockets)"]
    end

    Gateway --> WAF
    Decision -->|"ALLOW / APPROVED"| ToolRegistry["Tool Abstraction Layer"]
    Decision -->|"BLOCK (4xx)"| Rejected["Blocked Request Response"]

    ToolRegistry --> DB[("Database")]
    ToolRegistry --> FS[("Filesystem")]
    ToolRegistry --> REST["REST API"]
    ToolRegistry --> Email["Email / CRM / Slack / GitHub / AWS"]
```

### Entity-Relationship Diagram (Database)

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : "has"
    AGENTS ||--o{ AGENT_PERMISSIONS : "granted"
    AGENTS ||--o{ TOOL_EXECUTIONS : "performs"
    AGENTS ||--o{ RULE_VIOLATIONS : "triggers"
    AGENTS ||--o{ AUDIT_LOGS : "generates"
    RULES ||--o{ RULE_VIOLATIONS : "matched by"
    TOOL_EXECUTIONS ||--o{ RULE_VIOLATIONS : "flagged during"
```

---

## ⚙️ Setup Instructions

### 1. Quickstart with Docker Compose (Recommended)

Ensure Docker Desktop is running on your machine:

```bash
# 1. Copy environment template
cp .env.example .env

# 2. Build and start containers
docker compose up -d --build
```

#### Access Points:
| Service | Local URL |
|---|---|
| **Frontend Security Dashboard** | [http://localhost](http://localhost) |
| **Direct Vite Dev Server** | [http://localhost:5173](http://localhost:5173) |
| **Interactive API Docs (Swagger UI)** | [http://localhost:8000/docs](http://localhost:8000/docs) |
| **Backend Health Check** | [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health) |

---

### 2. Local Setup Without Docker (Native Development)

#### Backend (Python 3.12 + FastAPI):
```bash
cd backend
python -m venv .venv
source .venv/bin/activate    # On Windows PowerShell: .\.venv\Scripts\activate
pip install -r requirements.txt

cp ../.env.example ../.env
alembic upgrade head

uvicorn app.main:app --reload --port 8000
```

#### Frontend (React 18 + Vite):
```bash
cd frontend
npm install
npm run dev
```

---

### 3. Deploying to AWS ECS Fargate

Agent WAF ships with automated infrastructure scripts in [`deploy/aws/`](deploy/aws/):

#### Using PowerShell on Windows:
```powershell
.\deploy\aws\deploy-ecs.ps1 `
  -AwsAccountId "YOUR_AWS_ACCOUNT_ID" `
  -VpcId "vpc-xxxxxx" `
  -SubnetIds "subnet-aaaa,subnet-bbbb" `
  -SecurityGroupId "sg-xxxxxx" `
  -AwsRegion "us-east-1"
```

#### Using Linux / Git Bash:
```bash
AWS_REGION=us-east-1 ./deploy/aws/ecr-setup.sh
AWS_REGION=us-east-1 ./deploy/aws/secrets-setup.sh
AWS_ACCOUNT_ID=123456789012 VPC_ID=vpc-xxx SUBNET_IDS=subnet-a,subnet-b SECURITY_GROUP_ID=sg-xxx ACM_CERT_ARN=arn:aws:acm:... ./deploy/aws/ecs-service-setup.sh
```

---

### 4. Pulling Pre-Built Docker Hub Images

Pre-built multi-stage Docker images are available on Docker Hub:

```bash
docker pull bhoomash/agent-waf-backend:latest
docker pull bhoomash/agent-waf-frontend:latest
```

---

## 💡 Assumptions Made

The following key technical, operational, and threat-model assumptions were made during the design and implementation of Agent WAF:

1. **Mandatory Single Choke Point**: It is assumed that all AI agent tool calls are routed through `POST /api/v1/execute`. Direct tool access bypassing the gateway must be blocked at the network firewall level.
2. **Default-Deny Authorization Model**: Agents have **zero tool access by default**. An agent must be explicitly granted permission (`AgentPermission`) for specific tools and action types (`read`, `create`, `update`, `delete`, `execute`).
3. **Stateless Gateway with External State**: The backend API instances remain stateless, relying on **Redis** for sliding-window rate limiting, session tracking, and WebSocket broadcasting, and **PostgreSQL** for durable audit logs.
4. **Hot-Reloadable Dynamic Policy**: Policies defined in `rules.yaml` can be updated dynamically at runtime via `POST /api/v1/rules/reload` without restarting the server or breaking active WebSocket connections.
5. **Three-Tier Risk Decision Matrix**:
   - Risk Score `< 30`: Auto-allowed.
   - Risk Score `30 – 59`: Paused (`awaiting_confirmation`) until human security officer approval.
   - Risk Score `≥ 60` or Hard-Block (tool missing, sequence break, missing permission, rate limit breach): Rejected with immediate 4xx response.
6. **Isolated Sandbox Execution**: Concrete tools (Database, Filesystem, REST API, Email, CRM, Slack, GitHub, AWS) run inside sandboxed wrappers enforcing parameter sanitization and query bounds (`max_rows_per_query`, `max_payload_bytes`).

---

## 🤖 AI Planning & Architecture Document

The Agent WAF design and execution roadmap followed a structured AI Planning process:

### 1. Threat Matrix & Multi-Vector Inspection
- **SQL Injection**: Evaluates regex patterns for `UNION SELECT`, `DROP TABLE`, `OR 1=1`, stacked queries `;--`, and `xp_cmdshell`.
- **Prompt Injection**: Scans for system prompt overrides (`"ignore all previous instructions"`, `"developer mode"`, prompt exfiltration).
- **Command Injection**: Detects shell operators combined with destructive commands (`rm -rf`, `curl`, `wget`, `powershell`, `bash`).
- **XSS & Path Traversal**: Scans strings for `<script>` tags, inline handlers, `/etc/passwd`, and relative path navigation (`../../`).

### 2. Risk Calculation Algorithm
$$\text{Risk Score} = \text{Action Type Weight} + \sum \text{Matched Rule Severities} - \text{Agent Trust Factor}$$

- **Action Type Weights**: `read` (10), `create` (25), `update` (40), `delete` (70), `delete_all` (100).
- **Rule Severities**: `low` (+15), `medium` (+30), `high` (+50), `critical` (+70).

### 3. Detailed Technical References
For further in-depth architecture details, consult the included documentation suite:
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Comprehensive architectural deep dive & sequence flow.
- [`docs/API.md`](docs/API.md) — REST & WebSocket endpoint schemas and curl examples.
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — Detailed Docker Compose & AWS ECS deployment walkthrough.
- [`docs/DEVELOPER_GUIDE.md`](docs/DEVELOPER_GUIDE.md) — Extension points, code style, and test instructions.
- [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) — Dashboard guide for security officers and administrators.

---

## 📜 License

Licensed under the [MIT License](LICENSE).
