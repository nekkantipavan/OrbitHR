# ADR 0001: Technology stack

Status: accepted

- **Django (Python) modular monolith** for the core: HR, payroll and compliance are rule-heavy,
  CRUD-heavy and need a mature ORM, migrations and admin tooling.
- **Go** for the device gateway and the plant agent: many small concurrent connections from
  biometric/RFID devices, low memory, single static binary to install at a plant.
- **React + TypeScript + Tailwind** for the web app.
- **PostgreSQL 16** (row-level security, exclusion constraints), **Redis** for queues/streams.

Why a monolith first: one deployable, one transaction boundary, module boundaries enforced by
an import-linter contract instead of network calls. Modules can be split out later if a real need appears.
