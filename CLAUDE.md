# OrbitHR: instructions for Claude Code

Multi-tenant HRMS for manufacturing companies in India. Django core (`backend/`), Go device gateway
(`gateway/`), React + TypeScript + Tailwind app (`web/`). Plan documents (Product Plan and PRD,
Build Plan with Change Log) live in the owner's claude.ai Project "HRMS-draft1"; the Change Log is
section 14 of the Build Plan.

## First step, every time
Read `PROJECT.md`: goal, current status, what is ongoing and upcoming, open questions and decisions.
Then read `docs/ARCHITECTURE.md` before touching models or adding a module, and update it (and its Built/Planned markers) when structure changes.
Before ending a change, update `PROJECT.md` (Status, Ongoing, Upcoming, History) in the same commit.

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
- Module direction is `core -> accounts -> org -> shifts -> people -> rostering -> leave -> attendance -> payroll`; `lint-imports` enforces it. Cross-app access goes through ids, services or events.
- Write the failing test first, then the code. Run `make test` and `make lint` before every commit.

## Status and what comes next
See `PROJECT.md`. It is the single source of truth; do not duplicate status here.

## Open facts, do not guess
- Shift times are company settings entered in the app, not code. Do not hardcode shift codes or times.
- Whether General-shift staff rotate is a rotation-pattern setting; the old assumption (no) lives only in the shortcut to be removed.

## Commands
    make test        # backend + gateway + web (backend needs PostgreSQL where the app role is not a superuser)
    make lint
    cd web && npm run dev
