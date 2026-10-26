# FM Global Logistics — Lead Platform

The repository contains the FM Global Logistics Lead Generation & Social Profiling Platform. Business features are being added incrementally according to [`SLICES.md`](./SLICES.md).

## Stack

- Backend: Python 3.14, Django 6.0, Django REST Framework
- Database connection: PostgreSQL (local development through Docker Compose)
- Frontend: React, TypeScript, and Vite
- Local packaging: Docker Compose for development only

## Local setup

Requirements: Docker Compose, Python 3.14, Node.js 22.12 or newer, and npm.

1. Copy `.env.example` to `.env`. The included values are for local development only.
2. Start the local services:

   ```sh
   docker compose up --build
   ```

3. Open the frontend at <http://localhost:5173>. The API liveness endpoint is <http://localhost:8000/api/health/>.

The Compose configuration starts a local PostgreSQL 17 container but does not apply database migrations. S03 adds an empty initial migration for the `core` app; it creates no business tables. Apply it to the local development database with the command below. Do not use the development settings, local secrets, or development server for production.

### Run services without Docker

Backend, in one terminal:

```sh
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=true
export DJANGO_SECRET_KEY=local-development-only
export POSTGRES_HOST=localhost
export POSTGRES_PASSWORD=local-development-only
python manage.py runserver
```

Frontend, in another terminal:

```sh
cd frontend
npm install
npm run dev
```

For the non-Docker setup, start a PostgreSQL service and set the connection variables before running Django. The health view itself does not query the database, but Django's development server checks migration state during startup and therefore needs a reachable database.

## Configuration

`DJANGO_DEBUG` defaults to `false`. When debug is disabled, `DJANGO_SECRET_KEY` must be set and the local development secret is rejected. `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` are comma-separated allowlists. Local development defaults trust the Vite origins `http://localhost:5173` and `http://127.0.0.1:5173`; production deployments must set only their actual HTTPS origins. PostgreSQL is configured with `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT`.

The health endpoint returns only `{"status":"ok"}`. It is a liveness check and does not check database readiness or expose configuration. The Vite development server proxies `/api` requests to Django.

## Authentication foundation (S04)

The application uses Django's database-backed session authentication on same-origin API requests. Sign-in is available in the frontend; sessions use HTTP-only, SameSite=Lax cookies, CSRF protection on state-changing requests, and secure cookies whenever `DJANGO_DEBUG` is false. Serve production traffic over HTTPS. There is no public signup or external identity-provider integration.

Application roles are `admin`, `manager`, `caller`, and `researcher`. API access is deny-by-default: authenticated users also need a recognized role explicitly allowed by a view. Accounts without one of these roles are denied. Create an account from the backend container with `python manage.py provision_user <username> --role <role>`; the command prompts for a password without placing it in shell history. Django superusers receive the `admin` application role. List/detail views must use `PermissionScopedQuerysetMixin` and provide an explicit queryset policy; object access also requires a `can_access_object` checker. The role names are established, while detailed action/team visibility rules and the organizational identity source still need approval before those policies or a provider are configured.

## Shared API and UI patterns (S05)

Use `frontend/src/api/client.ts` for JSON requests. It includes credentials, adds a CSRF token to state-changing requests, and normalizes server errors into `ApiError` with a message, HTTP status and optional field messages. API errors use `{ "error": { "code": "...", "message": "...", "fields": {} } }`. Paginated list responses use Django REST Framework's `{ "count", "next", "previous", "results" }` format and a page size of 25. Use the shared `AppShell`, `Button`, `TextField`, `PageStates`, and `DataTable` components for consistent navigation, keyboard-accessible forms, loading/empty/error states, and tabular data. Example: `<TextField label="Work email" error={fieldErrors.email?.[0]} />`. Run `npm test` for the component and API-client tests; `npm run build` includes the TypeScript check.

## Company and lead schema (S06)

`Company` stores a name, optional domain/website, industry and location. Domains are normalized to lowercase hostnames and are intentionally not unique because subsidiaries may share a domain. `Lead` stores contact name/designation, optional company, business email/phone, contact location, industry/source, logistics needs/trade lanes, current owner, current lifecycle stage and timestamps. Names and email are trimmed and casefolded for lookup; phone normalization removes common visual separators without assuming a country code. `LeadSerializer` keeps owner, stage and derived lookup fields read-only until their assignment/transition workflows are implemented. Qualification decisions remain separate and will be added with S16; S06 does not add qualification outcomes or stage transition rules. The database enforces the approved minimum: a non-empty contact name plus at least one of business email, phone or company.

## Manual lead entry (S07)

After sign-in, callers, managers and admins can create a lead from the main page, including adding a company inline when needed. Leads a user can access can be edited at `/?lead=<id>`. The API exposes `POST /api/leads/`, `GET/PATCH /api/leads/<id>/`, `POST /api/companies/`, and a limited company-choice endpoint for the form. Contact name is required with at least one of business email, phone or company. Email uses Django's standard email validator; phone accepts digits, an optional leading `+`, spaces, parentheses, periods and hyphens, without country assumptions. Company websites use Django's standard URL validator. Blank optional fields are allowed. A new record with no source is attributed as `Manual entry`. Owner, lifecycle stage and derived normalized fields are read-only; create/edit history is deferred to S21.

## Lead list and search (S08)

After sign-in, the main page lists leads with 25 records per page. Search matches normalized contact name, email, phone, company name or company domain; filters support stage, owner ID/unassigned, company, industry, source, city, country and creation-date range. Invalid stages, owner/company identifiers, dates and overlong search/filter strings return field errors. Admins and managers can see all leads; callers can see and open only leads assigned to them; researchers cannot access lead list or detail. Unassigned leads are visible only to admins/managers. Caller-created leads remain unassigned until the S11 assignment workflow assigns them.

## Assignment and ownership history (S11)

Admins and managers can assign a lead to an active caller while creating it, or open a lead to reassign it or return it to the unassigned pool. Reassignments require a reason and record prior/new owner, actor and timestamp in one transaction; initial assignment is recorded as “Assigned when lead was created.” The form submits the owner it last read; stale updates return a conflict and require refreshing. Callers may view history only for leads currently assigned to them. The `assignment_committed` signal fires after the history event commits as an extension point for S15 notifications. Assignment logic is centralized in `core/assignment_service.py` for future strategies; no round-robin or team assignment is implemented because there is no team model. If the caller list is empty, create a caller account in the project terminal with `docker compose exec backend python manage.py provision_user YOUR_CALLER_NAME --role caller`; replace the placeholder and enter a password at the prompts, then refresh the app. APIs: `GET /api/assignees/`, `POST /api/leads/<id>/assignment/`, and `GET /api/leads/<id>/assignment-history/`.

## Lifecycle transitions (S12)

Managers and admins may move a lead to any defined stage, including reopening or returning it to an earlier stage. Each change requires a reason and is committed with append-only prior/new stage, actor and timestamp history. No additional stage data gates are enforced. The API requires the expected current stage, so stale updates return a conflict; callers may view history only for leads assigned to them. Stage transition history is separate from call dispositions. APIs: `POST /api/leads/<id>/stage-transition/` and `GET /api/leads/<id>/stage-history/`.

## Calls, notes and activity history (S13)

Callers can view and record calls only for leads assigned to them. Managers/admins can view and record calls for all leads; researchers have no access. A call records its date/time, actor, note, activity state (`scheduled`, `completed`, `cancelled`) and, when completed, exactly one approved disposition: Interested, Follow-up or Not Interested. A call disposition never changes the lead lifecycle stage. Original notes are immutable; authorized users append attributed corrections, preserving the original. Notes are limited to 2,000 characters and the UI advises recording business-relevant details only and avoiding sensitive personal information. Scheduled calls may be completed with a disposition or cancelled; each change records actor, time, disposition and reason. APIs: `GET/POST /api/leads/<id>/calls/`, `POST /api/calls/<id>/state/` and `POST /api/calls/<id>/corrections/`.

## Follow-ups (S14)

Open a lead to schedule and manage follow-ups. Choose the date and time in your browser's timezone; the form detects daylight-saving gaps and repeated local times, and the API stores timezone-aware timestamps in UTC. A follow-up on an assigned lead belongs to its current caller owner; for an unassigned lead, managers/admins choose a manager/admin assignee. Pending follow-ups transfer automatically when a lead is reassigned, with the prior assignee retained in history. Completed and cancelled follow-ups remain unchanged. Each schedule, reschedule, reassignment, completion or cancellation records its actor, time and reason where provided. Overdue is derived from the current UTC due time and scheduled state. S14 sends no reminders, notifications or escalations. APIs: `GET/POST /api/leads/<id>/follow-ups/`, `GET /api/leads/<id>/follow-up-assignees/`, `POST /api/follow-ups/<id>/reschedule/` and `POST /api/follow-ups/<id>/state/`.

## In-app notifications (S15)

Signed-in callers, managers and admins can open **Notifications** in the workspace header. Newly assigned callers receive an assignment notice. Scheduling, rescheduling or transfer of a follow-up notifies its assignee; completion or cancellation can notify its creator. Overdue notices are created idempotently when the inbox loads, so no background worker is required. Notices show generic summaries and a lead link; they do not include contact details. Each recipient can only list and mark their own notices read. Researchers do not have notification or lead access. No email, SMS, WhatsApp, telephony, or external delivery is configured. APIs: `GET /api/notifications/` and `POST /api/notifications/<id>/read/`.

## Human qualification (S16)

Open an existing lead to view its qualification decision and history. Admins and managers can record **Qualified** or **Not Qualified** with a required reason and evidence/source reference, or withdraw the current decision with a reason. Each decision is appended with actor and timestamp; stale updates conflict instead of overwriting newer decisions. Callers can read qualification history only for leads assigned to them, but cannot decide; researchers cannot access it. A qualification decision never changes lifecycle stage or booking state, and no AI makes this decision. Sales handoff readiness is shown separately as **Not assessed** until Sales approves its checklist. APIs: `GET/POST /api/leads/<id>/qualification/`.

## Professional profile links (S17)

Open a lead to add a manually supplied LinkedIn, Instagram or Facebook profile link and record its source. Only HTTPS links on the matching platform's official domain or subdomain are accepted. The app normalizes links for duplicate detection and never fetches them; every new or corrected link is shown as **Unverified**. Corrections preserve the prior URL and source with the correcting user, time and reason. Existing lead-access rules apply: callers can manage links only on assigned leads, managers/admins can manage all, and researchers are denied. APIs: `GET/POST /api/leads/<id>/profiles/` and `POST /api/profile-references/<id>/corrections/`.

## Duplicate review (S09)

Admins and managers can open **Review duplicates** from the lead directory. Candidates match normalized email or phone, or the same normalized contact name at a company with the same domain; name or company alone never creates a candidate. Each pair can be linked as related or marked not a duplicate, with an optional review note. These decisions are stored with the reviewer and timestamp, and both lead records remain intact. Merge is intentionally unavailable until the survivor-field and recovery policy is approved. The API is `GET /api/duplicates/` and `POST /api/duplicates/`.

## Spreadsheet imports (S10)

Admins can use **Import leads** from the lead directory to upload CSV or XLSX, map columns, preview validation and duplicate results, then commit valid rows. Limits are 5 MB, 5,000 non-empty data rows and 40 columns. The first worksheet is read for XLSX; formula cells are rejected. Upload data is parsed in memory and not written to disk. Import batches retain filename, uploader, timestamp, counts, row numbers, statuses, reasons and links to created leads; raw row values are not retained. Repeating a commit with the same idempotency key returns the original report. Existing normalized email/phone and same contact/domain matches, and repeated identifiers within one file, are flagged and skipped. The API is `POST /api/imports/preview/`, `POST /api/imports/commit/`, `GET /api/imports/` and `GET /api/imports/<id>/`.

## Database and migration conventions

- PostgreSQL 17 is the local and CI database version. Business schema changes must use incremental Django migrations.
- The first `core` migration is intentionally empty. Future slices add domain models and migrations; do not add speculative tables here.
- Django tests use the separate `POSTGRES_TEST_DB` database (default `test_lead_management`). Its name must start with `test_` and differ from `POSTGRES_DB`; Django recreates this test database for each run, so its role needs permission to create databases. The local Compose role has that permission.
- Run migrations only against the local Compose database. Never point these development commands at production.

## Canonical local checks

Start the local services and apply the empty baseline:

```sh
docker compose up -d --build
docker compose exec backend python manage.py migrate --noinput
```

Run the backend checks from the repository root:

```sh
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend ruff check .
docker compose exec backend mypy
docker compose exec backend python manage.py test
```

Run the frontend checks:

```sh
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
```

`npm run build` includes the TypeScript type check. The GitHub Actions workflow runs these checks and verifies that the empty `core` migration can be applied, reversed, and reapplied against an ephemeral PostgreSQL service.
