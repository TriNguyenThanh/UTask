<div align="center">

# UTask

### Agile Project Management for Student Teams

**Plan projects, track sprint progress, and review AI suggestions in an academic workspace.**

![React](https://img.shields.io/badge/React-Frontend-61DAFB)
![Django REST Framework](https://img.shields.io/badge/Django_REST_Framework-Domain_APIs-092E20)
![FastAPI](https://img.shields.io/badge/FastAPI-AI_Service-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-336791)
![Google ADK](https://img.shields.io/badge/Google_ADK-AI_Agent-4285F4)
![Docker](https://img.shields.io/badge/Docker-Containers-2496ED)

</div>

---

## Overview

**UTask** is an academic project management platform designed for university students and instructors working on team software projects. It brings Agile and Scrum workflows into the classroom, connecting courses, classes, and student groups directly with project planning, task execution, and progress tracking.

UTask combines a **Core Modular Monolith** (`apps/core-service`, covering Identity, Classroom, and Work) with dedicated services for **GitHub Integration** (`apps/integration-service`), **Notifications** (`apps/notification-service`), and **AI Assistance** (`apps/ai-service`), paired with a **React** web application (`apps/web`).

Progress metrics are calculated deterministically inside the Work domain from project and task data, independent of AI. The AI Service assists with planning and risk analysis by generating structured proposals for team members to review before any change is applied.

---

## Key Capabilities

| Area                | Capabilities                                                                 |
| ------------------- | ---------------------------------------------------------------------------- |
| Classroom & Teams   | Manage courses, classes, enrollments, open team formation, and topic proposals |
| Project Management  | Organize projects, team roles, custom Kanban workflows, comments, and files  |
| Backlog Planning    | Structure epics, tasks, subtasks, priorities, dependencies, and story points |
| Sprint & Kanban     | Plan sprints, track active board movement, and view burndown progress        |
| Progress Oversight  | Compute deterministic workload, completion metrics, and instructor oversight |
| GitHub Integration  | Connect repositories and link branches, commits, and pull requests to tasks  |
| AI Assistance       | Draft backlogs, decompose complex tasks, and surface delivery risks          |
| Notifications       | Deliver real-time in-app alerts and transactional email notifications        |

---

## AI Assistance

The AI Service API supports three structured workflows:

- **Backlog Generation:** Drafts an initial project backlog from project goals and scope for the team leader to review.
- **Task Decomposition:** Breaks a complex task into actionable subtasks using bounded task and project context.
- **Risk Analysis:** Identifies schedule, workload, and delivery risks across a project or sprint.

Requests run through a bounded workflow with strict schema validation, execution budgets, and authorized internal APIs.

> **Human-in-the-loop:** AI only produces structured proposals. Applying confirmed changes is always performed by the owning domain service after validating permissions and business rules.

See the [AI Service documentation](docs/ai-service/README.md) for architecture, service connections, and request processing.

---

## Technology Stack

| Layer               | Technology                              | Role                                                                                     |
| ------------------- | --------------------------------------- | ---------------------------------------------------------------------------------------- |
| **Frontend**        | React · Vite · TypeScript               | Single-page web application (`apps/web`)                                                 |
| **Core Service**    | Python · Django · Django REST Framework | Modular monolith for Identity, Classroom, and Work (`apps/core-service`)                 |
| **Domain Services** | Python · Django · Django REST Framework | GitHub Integration (`apps/integration-service`), Notifications (`apps/notification-service`) |
| **AI Service**      | FastAPI · Pydantic · Google ADK         | Bounded AI agent workflows and structured proposals (`apps/ai-service`)                  |
| **Database**        | PostgreSQL                              | `core_db` (Core) and isolated databases (`integration_db`, `notification_db`, `ai_context_db`) |
| **Background Jobs** | Celery · Redis                          | Scheduled tasks, outbox publishing, and asynchronous workers                             |
| **Messaging**       | Apache Kafka                            | Asynchronous domain event streaming via transactional outbox                             |
| **Object Storage**  | Cloudflare R2                           | Direct presigned uploads for avatars and task attachments                                |
| **Gateway & Infra** | Nginx · Docker Compose                  | Unified API routing and modular local/staging orchestration                              |
| **Testing**         | pytest · Vitest · React Testing Library | Unit, integration, contract, and architecture boundary tests                             |

---

## System Architecture

UTask separates concerns into a **Core Modular Monolith** for tightly coupled academic and work domains and independent services for external integrations, notifications, and AI workloads.

```text
React Web Application (apps/web)
        │ REST
        ▼
Nginx API Gateway
        ├── Core Service (apps/core-service — core_db)
        │     ├── Identity    (/api/auth/*)
        │     ├── Classroom   (/api/classroom/*)
        │     └── Work        (/api/work/*)
        ├── Integration Service    GitHub App, webhooks & repository activity (integration_db)
        ├── Notification Service   In-app alerts & SMTP email delivery (notification_db)
        └── AI Service             Bounded LLM workflows & proposals (ai_context_db)

Shared Infrastructure: PostgreSQL · Redis · Kafka · Cloudflare R2
```

- **Data ownership:** Each independent service owns its database and communicates strictly through REST APIs or Kafka events. Within `apps/core-service`, Identity, Classroom, and Work maintain module boundaries and communicate through explicit in-process interfaces (`interface.py`).
- **Communication patterns:** REST handles synchronous queries and commands; Kafka delivers asynchronous domain events via the transactional outbox pattern; Celery and Redis execute internal background jobs.
- **Strict boundaries:** Only the Integration Service calls the GitHub API. The AI Service never reads other services' databases directly and never mutates business data.

See [System Architecture](docs/system/architecture.md) and [Data Ownership](docs/system/data-ownership.md) for full details.

---

## Repository Structure

```text
UTask/
├── apps/
│   ├── core-service/          # Core Modular Monolith (Identity, Classroom, Work)
│   ├── integration-service/   # GitHub App & repository integration
│   ├── notification-service/  # In-app notifications & SMTP email delivery
│   ├── ai-service/            # Internal AI Service (FastAPI + Google ADK)
│   └── web/                   # React + Vite web application
├── contracts/
│   ├── api/                   # OpenAPI specifications
│   └── events/                # Kafka JSON event schemas
├── mock-data/                 # Core seed data, AI mock fixtures, and JSON examples
│   ├── domain.json            # Runtime AI context mock data
│   ├── chat.json              # Runtime AI chat mock data
│   ├── projects/              # Project examples
│   ├── tasks/                 # Task examples
│   ├── github/                # GitHub activity examples
│   └── evaluations/           # Evaluation input and expected-output examples
├── docs/
│   ├── core-service/          # Core Service architecture, domains, and operations
│   ├── system/                # Platform architecture, data ownership, ADRs, and infra
│   ├── integration-service/   # Integration Service documentation
│   ├── notification-service/  # Notification Service documentation
│   ├── ai-service/            # AI Service documentation
│   └── web/                   # Frontend documentation
├── infra/                     # Modular Docker Compose, Nginx, PostgreSQL, and env mappings
├── scripts/                   # Development, service discovery, and CI utilities
├── docker-compose.yml         # Local development stack
└── README.md
```

---

## Getting Started & Documentation

Start the default local backend stack (PostgreSQL, Redis, Nginx, `core-service`, `core-worker`):

```bash
docker compose up --build -d
```

Optional services are enabled via Docker Compose profiles (`kafka`, `integration-service`, `notification-service`, `ai-service`). See the [Local Development Guide](docs/system/infrastructure/local-development.md) for environment setup and prerequisites.

Detailed engineering documentation is maintained in Vietnamese under [`docs/`](docs/system/README.md):

| Resource                                                                      | Description                                                |
| ----------------------------------------------------------------------------- | ---------------------------------------------------------- |
| [Documentation Index](docs/system/README.md)                                  | Entry point for all system and service documentation       |
| [Core Service](docs/core-service/README.md)                                   | Identity, Classroom, and Work domain responsibilities      |
| [System Architecture](docs/system/architecture.md)                            | Service boundaries, data ownership, and communication      |
| [API & Event Contracts](contracts/api/README.md)                              | OpenAPI specifications and Kafka event schemas             |
| [Web Application](apps/web/README.md)                                         | Frontend setup, scripts, and development commands          |
| [Integration Service](docs/integration-service/README.md)                     | GitHub App integration, webhooks, and repository linking   |
| [Notification Service](docs/notification-service/README.md)                   | Event consumers, in-app notifications, and email delivery  |
| [AI Service](docs/ai-service/README.md)                                       | Architecture, integrations, and request lifecycle          |
| [Local Development & Infra](docs/system/infrastructure/local-development.md)  | Environment pipeline, Docker Compose, Kafka, R2, and CI/CD |
| [Architecture Decisions](docs/system/adr/README.md)                           | Architecture Decision Records (ADRs)                       |

---

<div align="center">

### UTask

**Project planning and progress tracking for student teams.**

</div>
