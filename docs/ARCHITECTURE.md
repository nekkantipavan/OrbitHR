# OrbitHR: architecture and data structure

How the whole platform is put together. `PROJECT.md` says where we are; this file says what the finished
system looks like and how each part fits. Every section is marked **Built** (exists in the code and is tested)
or **Planned** (a design decision, nothing built yet). Update the marker when the work lands.

Last updated: 26 Dec 2026 (employee record: contacts, statutory, bank built)

## 1. System overview

| Part | Technology | State |
| --- | --- | --- |
| Web app | React, TypeScript, Tailwind (`web/`) | Built: dashboard, sign-in, people list, employee detail (job, contacts, statutory, bank, documents, badges), shifts, roster, attendance (daily, corrections, overtime, settings), leave (requests, approvals, types, holidays, balances), payroll (runs, payslips, components, statutory rules, salary on the employee page), command palette |
| Core backend | Django + Django REST Framework (`backend/`) | Built: tenants, login, roles, org, people, shifts, roster, leave, attendance, payroll |
| Database | PostgreSQL 16 | Built: 38 tables, 37 with row-level security (all but `core_tenant`) |
| Device gateway | Go (`gateway/`) | Built: accepts and validates punches and publishes them to the Redis stream (503 to the device when Redis is down, so it retries) |
| Plant agent | Go (`agent/`) | Planned: runs inside a plant, talks to devices on the local network and buffers punches when the internet is down |
| Queue and cache | Redis | Built: the punch stream, read by the `worker` (`consume_punches`). Planned: background jobs, caching |
| File storage | Private folder on disk now (`ORBIT_FILES_DIR`); S3-compatible (MinIO locally) planned for the server | Built for employee documents; payslips and exports later |

```
Browser ──HTTPS──> Django API ──> PostgreSQL
                      ^   |
                      |   └──> Redis (jobs, events) ──> workers (payroll runs, reports, notifications)
Plant device ──> Go gateway ──> Redis stream ──> attendance worker ──> PostgreSQL
Plant agent (Planned) ──> Go gateway   (for plants with local-only devices)
```

## 2. How a request is handled (Built)

1. The browser calls `/api/v1/...` with its session cookie.
2. `TenantMiddleware` opens a database transaction and sets `app.tenant_id` from the session.
3. Django authentication runs. The `accounts_user` table is itself protected, so it returns nothing until the tenant is set.
4. The view reads or writes through the ORM. PostgreSQL applies the row-level security policy on every query.
5. The transaction ends and the tenant setting disappears with it, so it cannot leak to the next request on a pooled connection.

## 3. Multi-tenancy (Built; ADR 0002)

- One database, shared tables, a `tenant_id` on every company table.
- Every such table has `ENABLE` and `FORCE ROW LEVEL SECURITY` and a policy: `tenant_id = current_setting('app.tenant_id')`. No tenant set means no rows.
- The application's database role is not a superuser and has no BYPASSRLS. A test checks this, and another test fails if any tenant table lacks the policy.
- Login is by company code, username and password. A username is unique inside a company, not globally.
- Background jobs and commands must set the tenant explicitly with `tenant_context()`.

## 4. Backend layout (Built)

Django apps under `backend/apps/`, one per business area. Dependencies point one way, checked by `lint-imports`:

```
core  ->  accounts  ->  org  ->  shifts  ->  people  ->  rostering  ->  leave  ->  attendance  ->  payroll      (later apps sit above these)
```

An app never imports one above it. Cross-app access goes through ids, service functions or events, so that
modules (and later CLMS and Asset Management) can be added without rewiring what exists.

Shared code is in `backend/common/`: UUIDv7 ids, tenant helpers, the `BaseModel` and `TenantModel` base classes and the row-level-security helper.

### 4.1 Web design system (Built)

The web app follows one design language, taken from the reference HRMS screens: white page, Inter, a grouped sidebar (Overview, People, Time, Pay, Settings) with a dark pill for the open item, a top bar with breadcrumbs, search (Ctrl K) and the account menu, 24px panels, pill buttons and inputs, tinted numbered stat cards, status pills, tabs with an underline, tables with a grey header band, and month calendars (Monday first). Tokens are in `web/src/index.css`. Shared pieces: `components/ui.tsx` (PageHeader, StatCard, Pill, Avatar, SearchBox, EmptyState, Tabs, TabLinks, Pagination, Select, StatusPill, table classes), `components/Form.tsx` (inputs, buttons, Panel), `components/MonthCalendar.tsx`, `components/nav.ts` (menu and breadcrumbs). New pages use these; do not hand-roll headings, buttons or tables. Routes added by the polish: `/dashboard`, `/holidays`, `/attendance/calendar`, `/attendance/report`; employee detail uses `?tab=`.

## 5. Database: what exists today (Built)

Thirty-eight tables in all: the core, org and people tables below, then access and audit (5.1), the employee record (5.2), shifts and roster (5.3), attendance (5.4), leave (5.5) and payroll (5.6).

Every table has `id` (UUIDv7), `created_at`, `updated_at`. Every table except `core_tenant` also has `tenant_id`.

```mermaid
erDiagram
    core_tenant ||--o{ accounts_user : has
    core_tenant ||--o{ org_legalentity : has
    org_legalentity ||--o{ org_plant : owns
    org_plant ||--o{ org_orgunit : contains
    org_orgunit ||--o{ org_orgunit : "parent of"
    people_person ||--o{ people_employment : "job history"
    org_designation ||--o{ people_employment : "held as"
    org_grade ||--o{ people_employment : "paid at"
    org_plant ||--o{ people_employment : "works at"
    org_orgunit ||--o{ people_employment : "works in"
    org_costcentre ||--o{ people_employment : "charged to"
    people_person ||--o{ people_employment : "manager of"
```

| Table | Holds | Key rules |
| --- | --- | --- |
| `core_tenant` | One row per customer company: `code`, `name`, `status` (active or suspended) | `code` unique. The only table without row-level security |
| `accounts_user` | A login: `username`, `email`, `is_active`, `person_id` (link to a person, optional) | Username unique per company |
| `org_legalentity` | A registered company: name, PAN, TAN, PF code, ESI code, GSTIN | Statutory identity used later for payroll |
| `org_plant` | A site: code, name, state, address, latitude, longitude, geofence radius | Code unique per company. State drives Professional Tax and Labour Welfare Fund rules |
| `org_orgunit` | Department, section or line, nested through `parent`, optionally tied to a plant | Code unique per company |
| `org_costcentre` | Cost centre for charging payroll | Code unique per company |
| `org_designation` | Job title | Name unique per company |
| `org_grade` | Pay grade | Name unique per company |
| `people_person` | The human: employee code, name, date of birth, gender, workforce type (employee, trainee, apprentice, fixed term, contract, consultant), status (active, notice, exited), joined and exited dates | Employee code unique per company. Never deleted; a leaver gets status `exited` |
| `people_employment` | A period of employment: person, designation, grade, plant, department, cost centre, manager, default shift, `valid_from`, `valid_to` | The database rejects overlapping periods for one person and requires `valid_to` to be empty or later than `valid_from`. `valid_to` is exclusive; empty means current |

Why employment is separate from the person: a promotion, transfer or shift change adds a new dated row instead of overwriting the old one, so history, payroll for past months and audits stay correct.

### 5.1 Access and audit (Built)

| Table | Holds | Key rules |
| --- | --- | --- |
| `accounts_role` | A named set of permissions: `code`, `name`, `is_system` | Code unique per company. `hr_admin` and `viewer` are created for every company |
| `accounts_rolepermission` | One permission key on a role | Keys must exist in `accounts/catalog.py` |
| `accounts_userrole` | Which user holds which role | One row per user and role |
| `core_auditlog` | Who (`actor_id`), what (`action`, `object_type`, `object_id`), the details (`changes`), when | The database refuses UPDATE and DELETE on it, for everyone |

Permissions are a fixed list in code (`people.view`, `people.manage`, `people.sensitive.view`, `people.sensitive.manage`, `org.view`, `access.manage`, `audit.view`). After a release adds permissions, run `python manage.py sync_roles` to update every company's built-in roles. Until user administration screens exist, `python manage.py grant_role <company> <username> <role>` (with `--revoke` to remove) assigns roles. A viewset names the permission each action needs; an action with no entry is refused. Not yet built: limiting a role to one department, and screens and API calls to create custom roles and assign them (today roles are granted by code and by `create_tenant`).

### 5.1a User and role administration (Built, API and web screen)

Permission `access.manage`. `GET /permissions` (the catalogue with plain descriptions); `/roles` (list, create, change, delete: built-in roles are fixed, a custom role cannot be deleted while someone holds it); `/users` (list, create with a starting password checked by Django's validators, change email, roles and active flag; `POST /users/<id>/password` to reset). Switching a user off ends their open sessions at once (`get_user` refuses inactive users). A change that would leave nobody able to manage access is undone, and nobody can switch off their own login. Every change is audited by name and role, never by password. Web: Settings, Users and roles.

**Plant scoping:** `accounts_userplant` limits a login to some plants (no rows means all), set with `PUT /users/<id>/plants` (`access.manage`; never your own). `apps/accounts/scope.py` and `people.selectors.visible_people` apply it in every view that reaches a person or a plant; another plant's records answer 404. A person belongs to the plant of their job today (else their last, else their first coming one); someone with no job is visible only company-wide. A limited login never holds `access.manage`, `audit.view` or `shifts.manage`, and cannot change pay components, statutory rules, leave types, all-plant holidays or attendance rules. A limited login adds a person only together with their first job (`job` in `POST /people`) in one of its own plants. **A new endpoint that reaches a person or a plant must use these checks.**

### 5.2 Employee record (Built, API and web screen)

| Table | Holds | Key rules |
| --- | --- | --- |
| `people_personcontact` | Mobile, email, current and permanent address, emergency contact (with name and relation) | Mobile must be a valid Indian number, stored as 10 digits (+91 and spaces dropped). Emergency contact needs a name. One primary per kind |
| `people_personstatutory` | PAN, UAN, PF number, ESI number; one row per person | PAN format `AAAPL1234C`, UAN 12 digits, ESI 10 or 17 digits. Stored in capitals |
| `people_personbankaccount` | Holder, bank, account number, IFSC, primary flag | The API accepts the full number but only ever returns it masked (`XXXXXXXX3456`). One primary account per person; the same account cannot be added twice |
| `people_persondocument` | Type (offer letter, ID proof, certificate, ...), title, file, original name, size, optional expiry date, who uploaded | Only PDF, PNG and JPG whose content matches the extension; 5 MB limit. Stored under a random name in `documents/<company>/<person>/`, never the uploaded name. No public URL: download goes through the API, which checks the permission and sends it as an attachment. Deleting removes the file too |

Documents use the same permissions as statutory numbers, because an ID proof is as sensitive as the number on it. Uploads and removals are audited (type and title, never content).

Contacts need `people.view` to read and `people.manage` to change. Statutory numbers and bank accounts need `people.sensitive.view` and `people.sensitive.manage`, which the viewer role does not have. The audit log records which statutory fields changed but never their values, and only the last four digits of an account.

**Encryption:** PAN, UAN, PF number, ESI number and bank account numbers are encrypted before they reach the database (`common/fields.py`, Fernet from the `cryptography` package). The database holds text starting `enc:v1:`; the app reads and writes normal values. Keys are in the `ORBIT_FIELD_KEYS` setting, newest first. To rotate: put a new key first, run `python manage.py reencrypt_fields`, then remove the old key. Because the stored value is random, these columns cannot be searched, sorted or made unique in the database; the "same account twice" rule is checked in code. Lose the keys and these values are gone, so back them up apart from the database. Aadhaar is deliberately not stored.

**Not yet protected well enough for real data:** uploaded files are not virus-scanned or encrypted at rest (the server will use S3-compatible storage with encryption on), and keys come from an environment variable rather than a managed key store (KMS).

### 5.3 Shifts and roster (Built, API and web screens)

| Table | Holds | Key rules |
| --- | --- | --- |
| `shifts_shift` | Per company: code, name, optional start and end time, colour, in-use flag | Nothing is hardcoded. Code unique per company. Times are optional until the company enters them; a shift ending at or before its start runs past midnight. Shifts are deactivated, never deleted |
| `shifts_rotationpattern`, `shifts_rotationstep` | A repeating weekly sequence, one shift per week (for example SS then MS) | Steps are ordered; the same shift may appear more than once |
| `rostering_rosteroverride` | One person, one day, a different shift (or a day off) than the schedule gives | One per person per day; beats the schedule |

A job (`people_employment`) carries either one fixed `shift` or a `rotation_pattern` plus `rotation_start`, never both. The schedule is computed, not stored for every day: for a pattern, the week (Monday to Sunday) of `rotation_start` is step 1, the next week step 2, and the cycle repeats, also for weeks before the start. A person changing job part way through a week moves between plants and schedules on the day the new job starts. New companies are given SS, MS and GS (times empty) and a weekly SS/MS swap as ordinary editable rows (`seed_shifts`). Permissions: `shifts.view`, `shifts.manage`, `roster.view`, `roster.manage`.

Not yet: a minimum-rest rule at the MS to SS changeover, grace and break minutes on a shift, bulk roster edits.

### 5.4 Attendance (Built, API and web screens)

| Table | Holds | Key rules |
| --- | --- | --- |
| `attendance_device` | A punching device: code, name, plant, in-use flag, last time it reported | Code unique per company and cannot change (the gateway token uses it) |
| `attendance_badge` | A card or badge number given to a person | A badge number can be active for only one person at a time; stopping a badge keeps history |
| `attendance_punch` | One raw event from a device, kept as received | Unique per company on the gateway's punch id, so a retry or a double delivery counts once. `person` is empty when nobody owns the badge yet |
| `attendance_attendancepolicy` | One row per company: grace, half-day, full-day and overtime-threshold minutes | Defaults 10, 240, 480, 30; edited in the app |
| `attendance_attendanceday` | The worked-out day per person: shift, status, first in, last out, worked, late, left early, overtime | One per person per date. Rebuilt from punches whenever they change, so it is safe to recompute |
| `attendance_regularisation` | A request to correct one day (in and out time, reason) | One open request per person per day; out after in; the person who raised it cannot decide it |

How a day is worked out (`apps/attendance/services.py`): two timed shifts in a row split the time between them halfway; next to a day without shift times, a timed shift reaches 4 hours before its start or 6 hours after its end; two days without times split at midnight. Every punch belongs to exactly one day (a night shift's morning punch belongs to the day it started). First punch is in, last is out. No punch is Absent on a scheduled day and Off otherwise; one punch is Missing punch; worked time at or above the full-day minutes is Present, at or above the half-day minutes Half day, else Absent. Late and left-early are counted beyond the grace period and need shift times. Overtime is time beyond the shift length (beyond the full-day minutes when the shift has no times, all of it on a day off) and counts only once it reaches the threshold. An approved correction replaces the punches. With no punches, a day covered by approved leave is On leave and a holiday for the person's plant is Holiday, even for today and future days; a planned day off stays Off. Days that have not happened yet are not worked out, and today stays unmarked (not Absent) until the first punch arrives.

Flow: gateway, Redis stream `punches`, `consume_punches` (consumer group; a bad entry goes to `punches:dead` with the reason, a database failure is left pending and retried), `record_punch`, affected days recomputed. `compute_attendance --date` and the "Work out this day" button rebuild a day. Permissions: `attendance.view`, `.manage`, `.regularise`, `.approve`.

Read endpoints beyond the day list: `GET /people/<id>/attendance?from=&to=` (one person's days, feeds the month calendar) and `GET /attendance/report?plant=&from=&to=` (per-person status counts, marked days and late totals for a date range, permission `attendance.view`).

Leave and holidays feed the status (see 5.5). Not yet: weekly offs by rule, late-coming penalties, mobile or biometric enrolment.

### 5.5 Leave and holidays (Built, API and web screens)

| Table | Holds | Key rules |
| --- | --- | --- |
| `leave_leavetype` | Per company: code, name, paid or unpaid, days per calendar year (empty means no limit), in-use flag | Nothing hardcoded; code unique per company and fixed once made; deactivated, never deleted |
| `leave_holiday` | A date and name, for one plant or (plant empty) every plant | One per date for all plants and one per date per plant |
| `leave_leaverequest` | Person, type, first and last day, half day, working days counted, reason, status (pending, approved, rejected, cancelled), who raised and who decided it | End not before start; days are fixed when the request is made |

Rules (`apps/leave/services.py`): leave is counted in working days, meaning the days the person is scheduled to work (a planned day off on the roster is skipped) less holidays for their plant; a person with no schedule at all has every day counted. A request cannot run across two calendar years, cannot overlap another waiting or approved request, and cannot go over the type's yearly limit (days used plus days waiting). A half day is one day only and counts 0.5. The person who raised a request cannot decide it. Cancelling an approved request gives the days back. Approving or cancelling leave and adding or removing a holiday send a signal; attendance listens and refreshes the affected days. Leave is entered by HR on the person's behalf for now, because login users are not yet linked to employees. Permissions: `leave.view`, `leave.request`, `leave.approve`, `leave.manage`.

Not yet: see 6.4.

`GET /org-chart?plant=` (`people.view`, plant-scoped) gives today's departments with their people. `POST /auth/password` changes your own password (current one required; other sessions are signed out).

`POST /people/<id>/exit` closes the open job the day after the last working day and marks the person exited, or on notice if the day is still to come. `GET /people/<id>/settlement` (`payroll.view`) shows gratuity, loans owed and leave left.

`people_person` also holds `probation_ends` and `reports_to` (self link; the API returns `reports_to {id,name}` and `direct_reports`). `PUT /people/{id}/login` (`access.manage`) links one login to one employee (`User.person_id`); `/auth/me` returns `person_id`; `GET/POST /me/leave` lets that employee see balances and ask for leave (the person comes from the login, a second person still decides).

`apps/checklists` (Built; tables `checklists_templatetask`, `checklists_task`): `GET/POST /checklist-templates`, `DELETE /checklist-templates/{id}`, `GET/POST /people/{id}/checklist` (POST copies the templates once; a company with none gets editable starting rows), `POST /checklist-tasks/{id}/toggle`, `GET /checklists` (desk). `checklists.view` / `checklists.manage`; plant-limited. Layer: between `assets` and `talent`.

`apps/comms` (Built; tables `comms_ticket`, `comms_ticketnote`, `comms_announcement`): `GET/POST /me/tickets`, `GET /me/tickets/{id}`, `POST /me/tickets/{id}/notes` (own login only, internal notes hidden); `GET /tickets`, `GET/PATCH /tickets/{id}`, `POST /tickets/{id}/notes` (`helpdesk.view` / `helpdesk.manage`, plant-limited); `GET/POST /announcements`, `DELETE /announcements/{id}` (`announcements.manage`; readers see only current notices for their plant). Layer: above `checklists`.

`apps/assets` (Built; tables `assets_asset`, `assets_assetissue`): equipment register and who holds what. `GET/POST /assets`, `PATCH /assets/{id}` (retire only when nobody holds it), `GET/POST /people/{id}/assets` (issue), `POST /asset-issues/{id}/return`; one open issue per asset (database constraint); `assets.view` / `assets.manage`; plant-limited logins see stock and their own people's kit. Layer: between `expenses` and `talent`; the payroll exit settlement reads it for `assets_not_returned`.

`expenses_expenseclaim` (`/expense-claims`, `/{id}/decide`, `/{id}/paid`, `/{id}/receipt` for one private PDF, PNG or JPG up to 5 MB, replaceable while pending, stored under `receipts/<company>/` with a random name; a second person decides) and `GET /approvals`, one list of pending leave, corrections, claims and payroll runs that this login may decide. Layers: `expenses` sits above attendance, `inbox` on top.

`apps/talent` holds openings, candidates, training, appraisal, letter templates and POSH complaints (tables `talent_*`), plant- or person-scoped. POSH fields are encrypted and need `posh.manage`, held by the `posh_committee` role, not `hr_admin`. Letters replace a fixed set of `{placeholders}` and print with reportlab. `GET /analytics` gives headcount and movement.

`GET /attendance/compliance` checks worked-out days against the working-time limits held in the attendance policy; `GET /attendance/muster?month=` gives a mark per person per day. Both are read-only and plant-scoped (`attendance/compliance.py`).

Leave carried forward is held in `LeaveCredit` (one row per person, type and year), written by `POST /leave-rollover`; a type's `carry_forward_max` caps it.

## 6. Database: what is planned (Planned)

Column lists are intentionally short. Full column design happens when each module is built, test first. All tables below are tenant tables with row-level security.

### 6.1 Access and audit (core built, see 5.1)
- Plant limits, custom roles and user administration are built. Still planned: roles limited to a department, audit entries for every sensitive table (today: person create, job change, role grant and revoke).

### 6.2 Employee record (contacts, statutory, bank built, see 5.2)
- Documents and field encryption are built (see 5.2). Still planned: Aadhaar only if the pilot requires it (encrypted), `people_family`, `people_education`, `people_experience` as needed.

### 6.3 Shifts and attendance (built, see 5.3 and 5.4)
- Still planned: grace and break minutes per shift, a rest rule at the MS to SS changeover, weekly offs by rule, the plant agent for local-only devices.

### 6.4 Leave and holidays (basic version built, see 5.5)
- Still planned: accrual and carry forward through a `leave_ledger` (every credit and debit, so a balance can always be explained), leave policies by grade or workforce type, comp-off for work on a holiday, holidays by state, the shared approvals engine, employees applying for themselves.

### 5.6 Payroll (Built, first part: API and web screens)

| Table | Holds | Key rules |
| --- | --- | --- |
| `payroll_paycomponent` | Per company: code, name, earning or deduction, counts towards PF wage, counts towards ESI wage, reduced for unpaid days or fixed | Code unique and fixed once made; a deduction cannot be PF or ESI wage; deactivated, never deleted |
| `payroll_salaryassignment` | A person's salary for a period, with whether PF, ESI and Professional Tax apply | Dated like employment: the database refuses overlapping periods; a revision closes the open period |
| `payroll_salaryline` | The monthly amount of one component for a fully paid month | One line per component per salary |
| `payroll_statutoryrule` | A dated version of PF, ESI, Professional Tax (per state) or Overtime rules as data | Starts on the first of a month; one version per kind, state and date; checked on entry (slabs start at 0 with no gaps) |
| `payroll_payrollrun` | One month for one plant: draft or approved, who made, built and approved it, a summary | One run per plant and month; an approved run is frozen |
| `payroll_payslip` | Paid and unpaid days, gross, deductions, net, employer cost, and a snapshot of how it was reached | One per person per run; rebuilt whenever a draft run is built again |
| `payroll_payslipline` | Each earning, deduction and employer amount with its basis in words | Amounts rounded to the rupee |

Rules (`apps/payroll/services.py`): paid days come from attendance (present 1, half day 0.5, weekly off and holiday 1, paid leave 1, unpaid leave and absent 0). A missing punch or a day with no record stops the run unless the person building it accepts those days as unpaid. Days before joining or after leaving are not counted, and a person moving plant is paid by each plant's run for the days spent there. An earning is the full monthly amount times paid days over the days in the month, rounded to the rupee; fixed amounts can be exempted. Provident Fund is worked on the PF wage capped at the rule's ceiling. ESI applies only while the full-month ESI wage is within the threshold, is worked on the earned wage and rounded up. Professional Tax is a slab on earned gross using the rule for the plant's state, and a missing rule gives no tax line and a warning on the payslip. The rule version in force on the first of the month is used and its date is kept in the payslip snapshot. A run is prepared by one person and approved by another. Salary amounts are never written to the audit trail. Permissions: `payroll.view`, `payroll.manage`, `payroll.approve`; the Viewer role has none of them. No rates are built into the code: each company enters its own rule versions.

Labour Welfare Fund: a per-state `lwf` rule (`months`, `employee_amount`, `employer_amount`, optional `wage_ceiling` on gross) adds an employee deduction and an employer amount in those months only.

Loans and advances: `payroll_loan` (amount, monthly instalment, first month, status), `GET/POST /people/<id>/loans` and `POST /loans/<id>/cancel`. A run takes the instalment last, never below zero net pay, and records it in the payslip snapshot; what is repaid is read from approved payslips, and approval refuses a run that would take more than is owed.

Reports (`payroll/reports.py`, read-only, `payroll.view`, plant-scoped): `GET /payroll-reports/bonus?plant=&year=` (April to March, approved payslips, `bonus` rule), `gratuity?plant=&on=` (`gratuity` rule; six months or more of a part year rounds up once qualified) and `GET /payroll-runs/<id>/variance` (net pay against the previous month).

Income tax: a `tds` rule (`slabs` of from/to/rate, `standard_deduction`, `rebate_limit`, `cess_rate`). Each month takes (year's tax less tax already taken) over the months left in the April to March year, where the year's income is earlier payslips plus this month plus full months to come.

Overtime pay: an `ot` rule (multiplier, days divisor, hours per day) pays the month's attendance overtime minutes at multiplier x (full-month PF-wage components / days / hours) per hour, as the `OT` earning line; it counts as ESI wage and gross but not PF wage. No rule means no pay, with a payslip warning only when overtime exists.

Payslip PDFs (`apps/payroll/pdf.py`, reportlab): `GET /payslips/<id>/pdf` and `GET /payroll-runs/<id>/payslips.pdf` (one page per person), permission `payroll.view`, only once the run is approved. Drawn from the saved lines and snapshot, never recalculated; amounts as "Rs." with Indian digit grouping and net pay in words.

Bank transfer file: `GET /payroll-runs/<id>/bank-advice` (count, total, who is skipped and why; never shows account numbers) and `bank-advice.csv` (Sr, Employee code, Beneficiary name, Account number, IFSC, Bank, Amount, Narration). Approved runs only; needs `payroll.view` and `people.sensitive.view`; each download is audited by head count only. People with nothing to pay or no primary bank account are skipped and listed. This is a generic layout: a bank's own upload format (for example HDFC Enet) is added once the company has that bank's file specification.

Return files: `GET /payroll-runs/<id>/return-files` (preview: counts and who is left out, no identifiers), `pf-ecr.txt` (EPFO ECR text, one `#~#` separated line per member: UAN, name, gross, EPF, EPS and EDLI wage, EPF employee share, EPS share, EPF-EPS difference, days not worked, refund) and `esi-return.csv` (IP number, name, days, wages). Generic layouts to check against the portals' current templates. Approved runs only; same permissions and audit as the bank file. People with no UAN or ESI number are skipped and listed.

Not yet: see 6.5.

### 6.5 Payroll and compliance (first part built, see 5.6)
- Still planned: arrears for mid-month revisions, salary structures shared by grade, TDS surcharge and declarations, bank transfer file, ECR and ESI return files, challans, payslip PDF, variance report between months, full and final settlement.
- Rules live in data tables with effective dates, not in code, because rates and slabs change.

### 6.6 Other HR modules (order set in the Build Plan)
Expenses, appraisal, hiring and onboarding, documents and letters, exit and full and final settlement, POSH and the internal committee, announcements, helpdesk.

### 6.7 Cross-cutting patterns
- **Approvals engine:** `workflow_definition`, `workflow_instance`, `workflow_step`. Leave, expenses, regularisation and exits all use it.
- **Event bus:** modules publish events (employee joined, punch received, leave approved) and others react. This keeps modules apart and is how CLMS and Asset Management will plug in.
- **Effective dating:** anything that changes over time (job, pay structure, policy) is a dated row, never an overwrite.
- **Custom fields:** per-company extra fields on selected records, added when first needed.

## 7. Future modules: CLMS and Asset Management (Planned)

- **CLMS** (contract labour): contractors, contract workers (the existing `workforce_type` of `contract` already marks them), work orders, licences, wage compliance for contract labour. It reuses people, org, attendance and payroll.
- **Asset Management** (full module deferred, no date; the simple employee equipment register is built, see `apps/assets`): assets, categories, custody. It reuses the allocation pattern: one generic "this thing is allocated to this person for this period" table so that tools, uniforms and laptops need no special code.
- Both link to existing data through ids and events, not by editing the HR tables.

## 8. API conventions (Built for current endpoints)

- Base path `/api/v1/`. JSON. Session cookie with CSRF token on every write.
- Lists are paginated at 50 (`count`, `next`, `previous`, `results`) except small reference lists.
- Errors: 400 with field messages for bad input, 401 for failed sign-in (the same message whether the company, user or password was wrong), 403 when not signed in or not allowed.
- Every endpoint checks a named permission. `/auth/me` returns the user's permissions. `/people/{id}/contacts`, `/people/{id}/statutory` and `/people/{id}/bank-accounts` exist (permissions in 5.2). `/people/{id}` accepts PATCH to edit basic details (needs `people.manage`; a full PUT is refused; status cannot be set here; the audit entry names the fields, not the values) and `/people/{id}/employment` starts a new job period. `/roles` (needs `access.manage`) and `/audit-log` (needs `audit.view`, filter by `object_id` or `action`) exist.
- Planned: an audit entry for every write in every module.

## 9. Security and privacy

- **Built:** row-level isolation, hashed passwords, CSRF protection on sign-in and writes, no secrets in the repository, secret key required outside debug mode, role-based permissions on every endpoint (closed by default), an append-only audit trail.
- **Planned before real data:** plant and department scoping, audit of every sensitive change, encryption of sensitive fields (bank, Aadhaar), login throttling, backups with restore tested, HTTPS only, secure cookies, data retention and deletion rules for India's data protection law.

## 10. Environments and hosting (Planned)

| Environment | Where | Purpose |
| --- | --- | --- |
| Local | Developer's computer, Docker Compose | Building and testing |
| Demo | One small cloud server in an Indian region, Docker Compose, Caddy for automatic HTTPS | Showing friends and the pilot customer |
| Production | Managed PostgreSQL, separate app servers, backups, monitoring | Real customers |

Domain and server are deferred until the app is about 30% built. Until then, a temporary tunnel link from a developer's computer is enough for demos. Demo environments hold fake data only.

## 11. Testing and delivery

- Tests first. Backend: pytest against a real PostgreSQL. Gateway: Go tests with the race detector. Web: Vitest and Testing Library.
- CI (GitHub Actions) runs lint, import contracts, migration check and all tests on every push. **Written but not yet run on GitHub.**
- Work goes on branches and reaches `main` through pull requests.

**Training certificates:** `POST/GET /training-attendance/<id>/certificate` keep one private file per attendance row under `certificates/<company>/` with a random name (same type and size checks as documents and receipts); rows outside a login's plants answer 404.

`apps/inbox` also serves `GET /me/updates` and `POST /me/updates/seen` (own login only; reads leave, expenses, comms and payroll, stores only `accounts_user.updates_seen_at`; no new table).

`apps/payroll` also holds `SalaryStructure` / `SalaryStructureLine` (`GET/POST /salary-structures`, `DELETE /salary-structures/{id}`; `payroll.view` / `payroll.manage`). A structure is a template that the web form copies into a normal salary assignment; there is no link back.

`apps/payroll` reports also include `tax_statement(person, year)` behind `GET /people/{id}/tax-statement` and `GET /me/tax-statement` (financial year starting April `year`; approved payslips only; TDS read from each payslip's snapshot). No new tables.

`apps/accounts`: `User.totp_secret` (encrypted), `totp_enabled`, `totp_last_counter`; `POST /auth/mfa/setup|enable|disable`; `POST /auth/login` takes an optional `code` and answers 401 with `mfa_required: true` when the login has two-step on. `GET /auth/me` returns `mfa_enabled`.

Two-step sign-in also keeps hashed recovery codes (`User.totp_recovery`, returned once by `/auth/mfa/enable`), a failure count and lock time, and `POST /users/{id}/mfa-reset` (`access.manage`) clears it for a lost phone.

`apps/attendance`: `POST /regularisations/bulk` raises one pending `Regularisation` per person (no new table); approval is the normal `decide` call, so the rule that someone else approves still holds.

`apps/payroll`: `reports.run_check(run)` behind `GET /payroll-runs/{id}/check` (`payroll.view`, plant-scoped) reads people, salary, bank accounts, leave and attendance corrections; it changes nothing and has no table.

- Approval policies (Built): `org.ApprovalPolicy` (kind, sla_days) is set through `PUT /approval-policies/{kind}` (`access.manage`) and read by the inbox approvals list to flag overdue items.

- Document checking (Built): `people.PersonDocument.review_status` (pending, verified, rejected) set by `POST /people/{id}/documents/{doc}/review` (`people.sensitive.manage`); pending papers are listed by the inbox approvals view.

- Phone check-in (Built): `PUT /plants/{id}/geofence` (`attendance.manage`) sets the plant circle; `POST /me/check-in` creates a `Punch` (method mobile) via `attendance.services.mobile_punch` when inside the circle.

- Appraisal self-review (Built): `talent.AppraisalSelfReview` (one per cycle and person) written through `PUT /me/appraisals/{cycle}`; `GET /me/appraisals` shows own cycles and the final manager rating only; appraisal reviews carry `self_rating`.

- Department scoping (Built): `accounts.UserDepartment` limits a login to org units; `people.selectors.visible_people` applies it on top of the plant limit (children included). Plant-keyed records (payroll runs, devices, openings) use plant scope only.

`apps/attendance`: `GET /attendance/roster-rest?plant=&week=` (`attendance.view`) returns planned-rest warnings from `compliance.planned_rest_warnings`, which reads the roster through `rostering.services` and the policy's `rest_hours`. It lives in attendance because rostering sits below it in the import order.

`apps/people`: `Person.photo` (private file under `photos/<company>/<person>/`), `GET|PUT|DELETE /people/{id}/photo` (`people.view` to read, `people.manage` to change; PNG or JPG, 2 MB, magic bytes checked; audit `people.photo.set|remove`). `has_photo` is on the person payload.

`payroll_taxdeclaration` (Built): one row per person per financial year (`year` is the year it starts in): regime new or old, and the declared amount per section as JSON. Unique per person and year, row-level security. Rule kind `tds_old` holds the old-regime slabs, standard deduction, cess and `deduction_limits` (section to limit). `GET/PUT /me/tax-declaration?year=` for the person; `GET/PUT /people/{id}/tax-declaration?year=` (`payroll.view` / `payroll.manage`, plant-scoped). The monthly TDS uses the `tds_old` rule for a person who chose the old regime, counting each section up to its limit.
