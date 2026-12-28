# OrbitHR: project state

**Read this file before making any change. Update it in the same commit as the change.**
Last updated: 27 Dec 2026 (add employee screen)
Full structure of the platform and its database: `docs/ARCHITECTURE.md` (read it before touching models or adding a module).

## Goal
A multi-tenant HRMS for manufacturing companies in India, sold to any company. It is a clone of a
college HRMS in concept and modules, with a better interface. Campus modules (exams, hostel, library,
transport, students, teaching) are out. India only.

- Pilot customer exists. Plan for about 500 employees; it may be larger.
- Shifts: SS (Sun), MS (Moon), GS (General). Same timings at every plant. SS and MS rotate weekly.
- After HRMS: CLMS (contract labour management). Employee equipment (laptop, phone, ID card) issue and return is built; a full Asset Management module is deferred with no date. Shared masters,
  entity links, an event bus and an allocation pattern must keep both easy to add.
- Stack: Django core (`backend/`), Go device gateway and plant agent (`gateway/`, `agent/`), React + TypeScript + Tailwind (`web/`), PostgreSQL 16, Redis.
- Full plans live in the owner's claude.ai Project "HRMS-draft1": Product Plan and PRD (0.2), and the Build Plan with its Change Log (section 14).

## Status
| Area | State |
| --- | --- |
| Tenants, login by company code, row-level security | Done, 38 backend tests |
| Org structure (plants, departments, designations, grades, cost centres) | Done, read-only API |
| People and dated employment history | Done: list, create, edit basic details and change job, in the API and the web detail page. Exit done: last working day closes the job, with a settlement summary (gratuity, loans owed, leave left). Resignation with approval and People list filters done (28 Dec). Not yet: exit clearances, undoing an exit, moving someone from notice to exited by itself once the day passes, correcting past job periods |
| Go punch gateway (`POST /v1/punches`) | Done: device tokens carry the company (`company/device:token`); punches go to the Redis stream `punches` (tested against a real Redis; 503 when Redis is down so devices retry); without `REDIS_ADDR` it only logs, for local work |
| Payroll, first part | Done, API and web: pay components, dated salaries per person, dated statutory rules as company data (Provident Fund, ESI, Professional Tax by state), monthly runs per plant built from attendance and leave, payslips with a snapshot of how each figure was reached, prepared by one person and approved by another, payslip screen, settings screen, salary panel on the employee page. 262 backend tests, 50 web tests. No rates are in the code, so a company must enter its rule versions before PF, ESI or Professional Tax appear. Overtime pay done (a dated Overtime rule entered by the company). Payslip PDF done (one payslip or the whole run, after approval). PF (ECR) and ESI return files done in generic layouts. Bank transfer file done in a generic CSV layout (bank-specific layout waits for the bank's specification; HDFC named as the example bank). Not yet: arrears and investment declarations for TDS, paying bonus and gratuity through payroll, bank and return files, payslip PDF, variance report, full and final settlement |
| Leave and holidays | Done, API and web: company-defined leave types with a yearly limit, holidays for all plants or one, requests entered by HR for an employee, approval by a second person, balances, a working-day preview, cancelling; approved leave and holidays show on the attendance day. 236 backend tests, 43 web tests. Year-end carry forward, comp-off, per-type rules (notice, longest request, reason, probation) and employees applying for themselves are done (28 Dec). Not yet: monthly accrual, leave policies by grade, holidays by state, half-day leave shown differently from full-day on attendance |
| Attendance | Done, API and web: punches read from the stream by `consume_punches` (repeat-safe, bad entries to a dead-letter stream), daily attendance with late, early out, overtime, missing punch, corrections that need a second person to approve, overtime report, devices, badges, rules (grace, half and full day, overtime threshold) edited in the app; Run end to end with the real gateway binary, a real Redis and PostgreSQL (two punches plus a retry gave one present day). Leave and holidays now feed the status. Not yet: weekly offs by rule, grace and break minutes per shift, run in Docker or against a real device |
| React shell and interface | Done, restyled to match the reference screens on every page: dashboard, people list with paging, employee page with tabs, attendance (today, month calendar per person, date-range report, corrections, overtime), leave (applied, approvals, who is out calendar), holidays calendar, payroll, roster, shifts and settings pages; grouped sidebar, breadcrumbs, mobile menu, command palette. 54 web tests. Org chart by department and an account page (change your password) done. A top-bar count shows what waits for approval; basic analytics done. Not yet: notifications of other events, page-size choice, a chart by reporting manager |
| Employee equipment (`apps/assets`) | Done, API and web: register of equipment, issue to an employee (on joining or any time), return with condition, retire; Equipment register page; Assets section on the employee Profile (add and assign in one step, or issue from stock); the exit settlement lists what is not returned. Permissions `assets.view` and `assets.manage`; plant-limited logins only see stock and their own people's kit. |
| CI (backend, gateway, web), Docker Compose, ADRs 0001 and 0002 | Written, **not yet run** (no Docker where built) |
| Shift master, rotation patterns and weekly roster | Done, API and web (Shifts settings page, Roster page, job form uses the shift master). Shifts are company data; SS, MS and GS are only starting rows. Shift times are empty until entered. Not yet: rest rule at the MS to SS changeover, grace and break minutes |
| Employee record API: contacts, statutory IDs (PAN, UAN, PF, ESI), bank accounts (masked), with validation, permissions and audit | Done, API and web detail page. Documents (PDF, PNG, JPG up to 5 MB) stored in a private folder on disk (`ORBIT_FILES_DIR`), downloaded only through a permission check; PAN, UAN, PF, ESI and bank account numbers are now encrypted in the database (Fernet, keys in `ORBIT_FIELD_KEYS`, rotation with `reencrypt_fields`); 125 backend tests, 18 web tests. Not yet: S3/MinIO storage and encryption at rest for files, virus scanning, a managed key store (KMS) for the server |
| Roles, permissions (closed by default) and append-only audit log | Done, 58 backend tests, 10 web tests. User and role administration done (API and Settings screen). Plant scoping done: a login can be limited to chosen plants. Department scoping also done |

## Ongoing
Nothing in progress. Branch `phase-0-scaffold` holds all work so far and is not yet merged to `main`.

## Upcoming, in order
1. The owner tries each screen and answers the open questions below; then deepen the areas to match the pilot.
2. Run CI and Docker (not yet run), remaining Build Plan phases, then CLMS.

## Competitor comparison
See `docs/COMPETITIVE-GAPS.md` (greytHR, Keka, factory needs; complaints and the planned answer; build order). Build order: helpdesk and announcements, CSV export, Factories Act checks, self-service payslips, then notifications, MFA, comp-off, Form 16.

## Reference-screen gaps (checked 28 Dec against all 43 reference screens; campus items ignored)
Employee page: (personal details block built 28 Dec) Aadhaar name and date of birth, photo upload, one Save in the header, ID card tab (QR and RFID payload, print queue), Leave rules tab (personal notice days, default shift), Portal access details (can sign in, reset link).
People list: probation ends, notice and basic columns, plant and department filters, page size.
Dashboard and analytics: the seven cards (pending leave, present today, open openings, payroll drafts, onboarding), attendance donut, headcount trend, joins and exits, gender mix, recruitment funnel, tenure, time to hire.
Attendance: bulk mark on Today, check-in methods and geofence settings, Excel and PDF export.
Payroll: publish step, add payslip by hand, bank CSV and ECR buttons on the run page, per-row payslip PDF, salary structures and salary revisions.
Hiring and exit: pipeline board, new opening drawer, documents vault with approve and reject, resignations with approval, exit approval and F&F.
Settings: leave rules (reason required, block in probation, minimum notice, maximum days), year rollover, monthly accrual, comp-off, approval policies with SLA, devices registry, password and sessions, authenticator, notification channels and opt-outs.

## Open questions (do not guess)
- Start and end times for SS, MS and GS: no longer blocking. They become data entered in the shift master; enter them for the pilot when known.
- Do General-shift staff ever rotate to SS or MS? Becomes a rotation-pattern setting; the current code assumes no.
- Leave rules at the pilot: which leave types and yearly days, whether weekly offs count inside a leave range, accrual and carry forward, which holidays. The current defaults are in `docs/ARCHITECTURE.md` 5.5 and are all editable data except the counting rule.
- Payroll at the pilot: which pay components and how salaries are split (basic, HRA and so on), the PF, ESI and Professional Tax figures for their states, whether weekly offs and holidays are paid, how overtime is paid, the pay cycle and cut-off day.
- Pilot plants, go-live date, devices in use.
- Comp-off: today work on a day off still counts as overtime as well. Does comp-off replace overtime pay for that day, and does comp-off expire?
- Working-time limits: the defaults are 48 hours a week, 10.5 a day, 10 days in a row, 8 hours' rest and 75 overtime hours a quarter. Confirm each for the pilot's state (the overtime limit in particular is often higher).
- The newer screens (org chart to POSH) were checked in a real browser at desktop and phone widths on 27 Dec 2026 with demo data: layouts hold; the one fault found (dropdowns inside forms sitting beside their label) is fixed. Not checked with real pilot data.
- Hiring, training, appraisal, letters, POSH: these are first versions built without a written specification. Confirm the fields, stages, rating scale, letter wording, and who sits on the POSH committee. An HR administrator can grant the committee role (it is audited); decide whether that is acceptable.
- Not built: email/SMS/WhatsApp notifications (an in-app feed, My updates, is built), documents beyond employee files and letters. (Expense receipts and training certificates are built.)
- Expenses: categories, limits, whether a receipt is required, and whether claims are paid with salary (today they are only marked paid; receipts cannot be attached yet).
- TDS: slabs, standard deduction, rebate limit and cess are entered as a rule; have an accountant check them and a sample payslip before real use. Not built: old-regime investment declarations, income from a previous employer or from months paid outside this system, the official Form 16 and the quarterly return (a yearly summary of approved payslips exists as the tax statement).
- Bonus and gratuity: the pilot's rate, ceilings and qualifying periods (entered as rules), and whether they are paid through a payroll run or separately (today reports only). Bonus counts a month only when basic and dearness pay are within the eligibility wage.
- Labour Welfare Fund: the amounts and months for the pilot's states, who is exempt (today only an optional gross pay limit), and whether any state needs a percentage with a cap (not built).
- Plant-limited logins can add employees to their own plants (a new person is created with their first job). Confirm this is wanted.

## Decisions that shape the code
- Tenant isolation is done by PostgreSQL row-level security, not by app filters (ADR 0002). The app's DB role must not be a superuser or BYPASSRLS.
- The Django app is `core`, not `platform` (it shadows a standard library module).
- Base columns are only id, tenant, created_at, updated_at. Add is_deleted, version, custom_fields, created_by when first needed.
- Primary keys are UUIDv7 from `common/uuid7.py`.
- Shifts are per-company settings (shift master), not code. SS, MS and GS exist only as starting rows a company can edit.
- Leave is counted in working days (scheduled days less holidays) and the leave year is the calendar year, until the owner says otherwise (open question below).
- Pay is rounded to the rupee. Statutory rates and slabs are dated rule versions entered as data, never code. A payroll run is prepared by one person and approved by another, and approved runs are frozen.
- Punches are never edited; attendance days are derived from them and can be rebuilt at any time. A correction replaces a day's punches only after a second person approves it.
- Domain and server are deferred until the app is about 30% built; demos use a temporary tunnel link with fake data.
- Employment is effective-dated; the database rejects overlapping periods.
- Module direction is `core -> accounts -> org -> shifts -> people -> rostering -> leave -> attendance -> payroll`, enforced by `lint-imports`.

## Rules for any agent
- Commits are authored by the owner. No `Co-authored-by`, no Claude attribution.
- Never commit to `main`; use a branch and a pull request. Never commit secrets or `.env` files.
- Test first. Run `make test` and `make lint` before each commit.
- After each change: update the Status, Ongoing, Upcoming and History sections here, and add a row to the Change Log in the Build Plan doc (an agent that cannot reach the doc notes it under History so the owner can copy it).

## History
Newest first. One line per change: date, what, why.

| Date | Change | Why |
| --- | --- | --- |
| 28 Dec 2026 | Document requests (from the reference): staff ask for an employment, salary, experience or address letter (Documents); HR queue with Ready and Decline (a reason is required to decline), plant and department limited; the answer appears in My updates; table has row-level security | Reference document requests |
| 28 Dec 2026 | Expenses matches the reference: four summary cards (total, awaiting approval, approved, paid with amounts), status tabs with counts, search; reference notes saved in docs/REFERENCE-NOTES.md | Reference expenses screen |
| 28 Dec 2026 | Department scoping: a login can be limited to departments (sections and lines under them come along) in Users and roles; applies to everything reached through people visibility (people, leave, expenses, attendance by person, approvals). Plant-level items such as payroll runs, devices and openings stay plant-wide, so do not give department heads payroll access; table has row-level security | Reference department scoping |
| 28 Dec 2026 | Appraisal self-review: employees rate themselves (1 to 5, comments) in My appraisal while the cycle is open and their review is not final; managers see the self-rating beside theirs; the manager's rating stays hidden until final; table has row-level security | Reference appraisal self-review |
| 28 Dec 2026 | Phone check-in with geofence, OFF by default per plant (explicit switch in Attendance settings; the dashboard card is hidden when off); when on, employees punch only inside the circle; method mobile, 60 s double-press guard, audited circle changes. GPS can be faked, so treat as convenience not proof | Reference check-in methods and geofence |
| 28 Dec 2026 | Devices registry health: each punch device shows Reporting, Quiet for over a day or Never reported, with a warning when any active machine has gone quiet (screen existed; web only) | Reference devices registry |
| 28 Dec 2026 | Documents vault checking: each uploaded paper is To check, Verified or Rejected (with a reason); Verify and Reject on the employee Documents tab; unchecked papers appear in Approvals as kind Document | Reference documents approve/reject |
| 28 Dec 2026 | Approval time limits: HR sets days per kind of request (leave, attendance, expense, resignation, payroll); waiting items show their age, overdue ones are tagged and listed first; `ApprovalPolicy` table in org with row-level security | Reference approval policies with SLA |
| 28 Dec 2026 | Hiring pipeline board: candidates in columns by stage (applied to rejected) with a move control, on the Hiring page; uses the existing candidates API and shares its list with the add form. Change Log row still to be copied into the Build Plan | Reference hiring pipeline board |
| 28 Dec 2026 | Payroll pre-run check: `GET /payroll-runs/{id}/check` lists, before building, people with no salary and unsettled days ("fix first") and people with no bank account, pending leave or corrections this month, and missing PF/ESI rules ("check"); shown as Before you build on the run page. Change Log row still to be copied into the Build Plan | Payroll error complaint about greytHR and Keka |
| 28 Dec 2026 | Mark many: `POST /regularisations/bulk` (one in/out time for up to 300 people on one day; raises pending corrections that someone else approves, skips people already waiting, overnight times end next morning; `attendance.regularise`, plant-scoped) and the Attendance tab Mark many. Change Log row still to be copied into the Build Plan | Reference attendance bulk mark |
| 28 Dec 2026 | Two-step sign-in with an authenticator app (own TOTP code in `accounts/totp.py`, tested against the RFC 6238 vectors): `/auth/mfa/setup`, `/enable`, `/disable`; login asks for the code once on; a code works once. Eight one-time recovery codes are shown once at setup (stored hashed); five wrong codes lock the login for 15 minutes; an administrator can clear a lost phone with `POST /users/{id}/mfa-reset` (Access settings, Reset two-step). Known gap: the secret is stored unencrypted in the database. Change Log row still to be copied into the Build Plan | Sign-in security gap |
| 28 Dec 2026 | Annual tax statement: `GET /people/{id}/tax-statement?year=` (payroll.view, plant-scoped) and `GET /me/tax-statement?year=` from approved payslips (gross, PF, TDS, net by month and total), CSV export, on the person's Payroll tab and on My payslips. It says plainly that it is not the official Form 16. Change Log row still to be copied into the Build Plan | Form 16 gap; official Form 16 still needs TRACES |
| 28 Dec 2026 | Salary structures: named pay templates (`/salary-structures`, tables `payroll_salarystructure` and `_line`, RLS); pick one on a person's Payroll tab to fill the salary form, or save the form as a structure. Copied, not linked, so changing a structure never changes anyone's pay. Change Log row still to be copied into the Build Plan | Reference salary structures; greytHR/Keka both have them |
| 28 Dec 2026 | ID card tab on the employee page: printable card with the active badge number; printing hides the app menus. Change Log row still to be copied into the Build Plan | Reference ID card screen |
| 28 Dec 2026 | My updates: `GET /me/updates` (last 30 days of decisions on own leave and expenses, HR ticket replies, new payslips, current notices; unread count from `User.updates_seen_at`) and `POST /me/updates/seen`; page /updates. Change Log row still to be copied into the Build Plan | Notifications gap against greytHR and Keka |
| 28 Dec 2026 | Income tax surcharge with marginal relief, as an optional part of the TDS rule (no rates in code). Change Log row still to be copied into the Build Plan | TDS gap |
| 28 Dec 2026 | Dashboard cards for joins this month and open positions; analytics by gender, time with the company and six months of joins and exits. Change Log row still to be copied into the Build Plan | Reference-screen gap |
| 28 Dec 2026 | People list filters by plant, department, status and probation. Change Log row still to be copied into the Build Plan | Reference-screen gap |
| 28 Dec 2026 | Resignation with approval: employee sends or withdraws it, HR accepts (records the exit) or rejects; shows in Approvals (`/me/resignation`, `/resignations`, new table). Change Log row still to be copied into the Build Plan | Exit workflow gap |
| 28 Dec 2026 | Comp-off for work on a day off or holiday, given by someone else, adds to leave balance (`/attendance/comp-off`, new table). Change Log row still to be copied into the Build Plan | Comp-off gap |
| 28 Dec 2026 | Year-end leave carry forward with a limit per leave type (`POST /leave-rollover`, new table). Change Log row still to be copied into the Build Plan | Year rollover gap |
| 28 Dec 2026 | Leave types can require notice, a reason, a longest request and bar probation (migration); all off by default. Change Log row still to be copied into the Build Plan | Company leave policy |
| 28 Dec 2026 | Employees see their own approved payslips and download the PDF (`/me/payslips`). Change Log row still to be copied into the Build Plan | Self-service |
| 28 Dec 2026 | Working-time compliance report and muster roll (`GET /attendance/compliance`, `/attendance/muster`); limits are attendance settings (migration). Change Log row still to be copied into the Build Plan | Factories need evidence of hours and rest |
| 28 Dec 2026 | Export CSV on leave requests, attendance, attendance report, overtime, payroll run, payroll reports and expenses. Change Log row still to be copied into the Build Plan | Export is a common complaint about the competitors |
| 28 Dec 2026 | CSV export helper (`lib/csv.ts`, formula-safe) and Export CSV on the People and Equipment lists | Customisable reports and export is the top complaint about greytHR and Keka; more lists follow |
| 28 Dec 2026 | Helpdesk and announcements: new `comms` app, employees raise and follow tickets (Help), HR answers with internal notes and status/priority (Helpdesk), plant-aware notices | Both greytHR and Keka have a helpdesk; answers the slow-support complaint |
| 28 Dec 2026 | Onboarding and offboarding checklists: new `checklists` app, templates (starting rows for a new company), per-person tasks, Onboarding tab and desk page, exit checklist on the profile | Reference onboarding desk and exit screens |
| 28 Dec 2026 | Personal details on the profile: middle and display name, work and personal email, work phone, marital status, nationality, mother tongue, home state, T-shirt size, addresses, background | Reference employee page |
| 28 Dec 2026 | Employment record on the profile: probation end, reports to, direct reports, quick links; My leave page for logins linked to an employee | Owner's reference screens; staff self-service |
| 28 Dec 2026 | Employee page restyled toward the reference (flat sections, Assets on Profile); Portal access tab links a login to an employee (`PUT /people/{id}/login`, `person_id` on `/auth/me`); `GET/POST /me/leave` for an employee's own leave (web page for it not built yet) | Owner's reference screens; staff are employees with logins |
| 28 Dec 2026 | Employee equipment: register, issue and return, settlement shows unreturned items | Owner needs provisioning and deprovisioning of laptops etc. at joining and exit |
| 27 Dec 2026 | Training certificates: one private PDF, PNG or JPG (5 MB) per attendance row, same checks as receipts, follows plant limits, audited | Attendance could be recorded but not proven |
| 27 Dec 2026 | Receipts on expense claims: one PDF, PNG or JPG (5 MB) per claim, attached while pending, kept private and served only through a permission check, audited | Claims had no proof attached |
| 27 Dec 2026 | Add employee screen (web had none): person and first job created together; a plant-limited login may add people to its own plants only | Closes the plant-limited question; people could only be added through the API |
| 27 Dec 2026 | Browser check of the newer screens at desktop and phone widths; dropdowns in forms now stack under their label like other fields | Closes the open check noted after the talent screens |
| 26 Dec 2026 | Added `RUNNING.md` and `backend/demo_data.py` (local demo records). Change Log row still to be copied into the Build Plan | So the owner can run and check the screens |
| 26 Dec 2026 | Phone-width and label fixes on the newer screens, from reading the code. Change Log row still to be copied into the Build Plan | No browser could be installed where the work was done |
| 26 Dec 2026 | Basic versions of hiring, training, appraisal, letters, POSH complaints (new app `talent`) and headcount analytics; new permissions and a `posh_committee` role that HR administrators do not hold by default (run `sync_roles`); access tests updated for that rule. Change Log row still to be copied into the Build Plan | Reference areas; built from general practice, the pilot's needs are not known yet |
| 26 Dec 2026 | Expense claims (new app `expenses`) and one approvals list (new app `inbox`); three `expenses.*` permissions, run `sync_roles` after updating. Change Log row still to be copied into the Build Plan | Reference areas |
| 26 Dec 2026 | Exit: `POST /people/<id>/exit` and `GET /people/<id>/settlement`, panel on the employee profile. Change Log row still to be copied into the Build Plan | Reference area; payroll and returns already use the last working day |
| 26 Dec 2026 | Org chart by department (`GET /org-chart`) and Account and security page (`POST /auth/password`). Change Log row still to be copied into the Build Plan | First of the remaining reference areas |
| 26 Dec 2026 | TDS: dated `tds` rule (rate slabs, standard deduction, rebate limit, cess) spread over the financial year on payslips. Change Log row still to be copied into the Build Plan | Last planned payroll part |
| 26 Dec 2026 | Bonus and gratuity reports (dated `bonus` and `gratuity` rules) and a month-to-month variance panel on the run page. Change Log row still to be copied into the Build Plan | Next payroll parts |
| 26 Dec 2026 | Loans and advances: `payroll_loan`, monthly recovery on payslips without going below zero, panel on the employee page. Change Log row still to be copied into the Build Plan | Next payroll part |
| 26 Dec 2026 | Labour Welfare Fund: dated per-state `lwf` rule (months, employee and employer amounts, optional gross limit) on payslips and in Payroll settings. Change Log row still to be copied into the Build Plan | Next payroll part |
| 26 Dec 2026 | Attendance: neighbouring days now share one boundary, so no punch falls between two days. Days already worked out change only when recomputed. Change Log row still to be copied into the Build Plan | A very late way out was dropped, which lost overtime |
| 26 Dec 2026 | Plant scoping: `accounts_userplant` table, `PUT /users/<id>/plants`, plant picker on Users and roles; a limited login sees only its plants' people, attendance, roster, leave, holidays, devices and payroll, and cannot change company-wide settings or manage users. Change Log row still to be copied into the Build Plan | Next step in the plan |
| 26 Dec 2026 | PF rules can set their own pension and EDLI wage ceilings; return files carry the full name. Change Log row still to be copied into the Build Plan | Pension share was overstated if the PF ceiling was set above the pension ceiling |
| 26 Dec 2026 | User and role administration: `/users`, `/roles` (create, change, delete custom), `/permissions`, password reset, switch off with immediate effect, last-administrator guard, audit; web Users and roles page under Settings | Next step in the plan; until now logins could only be made from the command line |
| 26 Dec 2026 | PF (ECR) and ESI return files: preview, `pf-ecr.txt`, `esi-return.csv` for approved runs; payslip snapshot keeps the ESI wage; panel on the run page | Fourth of the remaining payroll parts; generic layouts as the owner asked |
| 26 Dec 2026 | Bank transfer file: approved runs give a preview (count, total, people skipped with reason) and a generic CSV, audited, behind payroll.view plus people.sensitive.view; panel with download on the run page | Third of the remaining payroll parts |
| 26 Dec 2026 | Payslip PDF: `payroll/pdf.py` with reportlab, two download endpoints (one payslip, whole run) allowed only for approved runs, download buttons on the run and payslip pages; `reportlab` added to requirements, `pypdf` to dev requirements | Second of the remaining payroll parts |
| 26 Dec 2026 | Overtime pay: new `ot` rule kind (migration 0003), `OT` earning line from attendance overtime minutes, snapshot and warnings, Overtime option in Payroll settings | First of the remaining payroll parts |
| 26 Dec 2026 | Interface polish to match the reference HRMS: Inter font and design tokens, shared components, new shell (grouped sidebar, top bar with breadcrumbs, mobile drawer), Dashboard, People list with paging, employee page tabs, attendance month calendar and date-range report (new `GET /attendance/report`), Leave tabs with a who-is-out calendar, Holidays calendar page (moved out of Leave settings), payroll, roster, shifts and settings pages restyled | Owner asked for the reference look across the app before continuing |
| 26 Dec 2026 | Payroll, first part: new app `payroll` (7 tables, row-level security), pay components, dated salary assignments, dated statutory rules (PF, ESI, Professional Tax), monthly runs and payslips with proration, second-person approval, three new permissions; layer order now ends with payroll; web Payroll, run, payslip and Payroll settings pages and a Salary panel on the employee page | Next step in the plan; pay depends on attendance and leave, which are now built |
| 26 Dec 2026 | Leave and holidays: new app `leave` (3 tables, row-level security), leave types, holidays, requests with second-person approval, balances and preview; attendance gains On leave and Holiday statuses and refreshes days when leave or holidays change (signal); four new permissions; layer order now includes leave between rostering and attendance; web Leave and Leave settings pages and a balances panel on the employee page | Next step in the plan; decides whether a day with no punches is Absent |
| 26 Dec 2026 | Attendance: new app `attendance` (6 tables, row-level security); `consume_punches` worker reads the Redis stream and `compute_attendance` rebuilds a day; day rules (shift window with night shifts, grace, half and full day, overtime threshold); corrections with a second-person approval; overtime report; devices, badges and rules screens; four new permissions | Second of the two steps asked for |
| 26 Dec 2026 | Gateway publishes punches to a Redis stream; device tokens now name the company; compose gets a `worker` service and CI a Redis service | First part of the attendance step |
| 26 Dec 2026 | Shifts and roster: new apps `shifts` (shift master, rotation patterns) and `rostering` (weekly roster, day overrides); `Employment.default_shift` replaced by a shift link or a rotation pattern, existing values converted by the migration; four new permissions; hardcoded SS, MS and GS removed from the web app; layer order now core, accounts, org, shifts, people, rostering | Next step in the plan; shift times are now data, which removed the blocker |
| 26 Dec 2026 | Edit a person's basic details (`PATCH /people/<id>`, audited by field name only; status and a full replace are refused) and change job from the web (new Basic details and Change job panels) | Next step in the plan |
| 26 Dec 2026 | Field encryption: `EncryptedCharField` for PAN, UAN, PF, ESI and bank account numbers; keys from `ORBIT_FIELD_KEYS` with rotation (`reencrypt_fields`); migration encrypts existing rows; duplicate-account check moved from a database constraint into code | Required before any real employee data |
| 26 Dec 2026 | Employee documents: `people_persondocument` table (row-level security), upload, list, download and delete API; files checked by real content (not just the name), 5 MB limit, random stored names in a per-company folder, no public URL; web Documents panel | Next step in the plan |
| 26 Dec 2026 | Employee detail page in the web app (job, contacts, statutory numbers, bank accounts; sensitive sections only for users with the permission); `grant_role` command; web app no longer retries refused (4xx) requests | Found by running the real app: an existing demo admin had no role after RBAC, and a 403 hung on Loading |
| 26 Dec 2026 | Employee record backend: contacts, statutory IDs, bank accounts; two new permissions (`people.sensitive.view` and `.manage`); `sync_roles` command; 3 tables; full account number never returned by the API | Next step in the plan |
| 26 Dec 2026 | Roles, permissions and audit log: 4 new tables, every endpoint now needs a named permission, `/auth/me` returns permissions, `/roles` and `/audit-log` added, job and person changes are audited, web shows a no-permission message. Layer order changed to core, accounts, org, people | Next step in the plan; every later module needs it |
| 26 Dec 2026 | Added `docs/ARCHITECTURE.md`: system overview, current tables, planned tables, hosting plan | Owner asked for the whole structure in one file |
| 26 Dec 2026 | Decision: shifts become company settings, not hardcoded; domain and server deferred | Owner decision; removes the shift-timing blocker |
| 26 Dec 2026 | Added this file and `CLAUDE.md` | One place for goal, status and rules, so any agent has context |
| 26 Dec 2026 | React app shell: sign-in, employee list with shift chips, Ctrl K palette; web job in CI | Phase 0 deliverable |
| 26 Dec 2026 | Commits re-authored as the owner (GitHub noreply address) | Owner is the sole contributor |
| 26 Dec 2026 | Go punch gateway with device tokens and repeatable punch ids | Phase 0 deliverable |
| 26 Dec 2026 | Backend: tenants, login, org, people, row-level security, 38 tests, import contracts | Phase 0 and first Phase 1 slice |
| 26 Dec 2026 | Repo scaffold: CI, Compose, Dockerfiles, ADRs, README | Phase 0 |
| 21 Dec 2026 | Product Plan, PRD and Build Plan written; stack and phases chosen | Owner request |
