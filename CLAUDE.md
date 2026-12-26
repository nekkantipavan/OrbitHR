# OrbitHR: instructions for Claude Code

Multi-tenant HRMS for manufacturing companies in India. Django core (`backend/`), Go device gateway
(`gateway/`), React + TypeScript + Tailwind app (`web/`). Plan documents (Product Plan and PRD,
Build Plan with Change Log) live in the owner's claude.ai Project "HRMS-draft1"; the Change Log is
section 14 of the Build Plan.

## Working agreement
- Work through the phases in the Build Plan in order. Do not stop to ask what comes next; do the next
  step, then report. Ask only when a decision is missing that cannot be undone or that the plan does not settle.
- Show the work: small commits, each with a clear message, so the owner can follow along in VS Code.
- Commits are authored by the owner. Never add a `Co-authored-by` line or any Claude attribution.
- Never commit to `main`. Work on a branch and open a pull request.
- Never commit secrets or `.env` files.
- After each step, add a row to the Change Log (what changed, why, date) and update the "Pending confirmations" list.

## Rules that must not be broken
- Every tenant table extends `TenantModel` and calls `enable_tenant_rls()` in a migration. The test
  `test_every_tenant_table_has_row_level_security` enforces this.
- The runtime database role is never a superuser and never has BYPASSRLS, or tenant isolation silently stops.
- Module direction is `core -> org -> people/accounts`; `lint-imports` enforces it. Cross-app access goes through ids, services or events.
- Write the failing test first, then the code. Run `make test` and `make lint` before every commit.

## Done so far (branch `phase-0-scaffold`)
Tenants and login by company code; org structure; people with dated employment; Go punch gateway
(`POST /v1/punches`); React sign-in, employee list, command palette; CI; ADRs 0001 and 0002.

## Next, in order
1. Change Log rows for everything above (repo attached, pilot of about 500 employees, `core` instead of `platform`, trimmed base columns, web app).
2. Roles and permissions (RBAC) and an audit trail, since every later module needs them.
3. Employee record: profile, job history, documents, emergency contacts, bank and statutory details (PF, ESI, UAN, PAN).
4. Shift master and weekly roster: SS (Sun), MS (Moon), GS (General). Rotation is weekly between SS and MS.
5. Attendance: consume punches from the gateway through a stream, daily attendance, regularisation, overtime.
6. Leave and holidays, then payroll and statutory compliance, then the remaining Build Plan phases.

## Open facts, do not guess
- SS, MS and GS start and end times (same for every plant) have not been given. Ask the owner before building the roster.
- Whether General-shift staff ever rotate is unconfirmed; the code assumes they do not.

## Commands
    make test        # backend + gateway + web (backend needs PostgreSQL where the app role is not a superuser)
    make lint
    cd web && npm run dev
