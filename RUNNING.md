# Run OrbitHR on your computer

Run these in the terminal of VS Code or Antigravity. All data below is made up.

## 1. Install once
- Git, Python 3.12 or newer, Node.js 22, PostgreSQL 16.
- Only for device punches (optional): Redis and Go 1.24.

## 2. Get the code

```
git clone -b phase-0-scaffold https://github.com/nekkantipavan/OrbitHR.git
```

```
cd OrbitHR
```

## 3. Create the database (once)
The app's database user must **not** be a superuser, or companies could see each other's data.
Open `psql` as the PostgreSQL superuser (Windows: "SQL Shell (psql)"; Mac: `psql postgres`;
Linux: `sudo -u postgres psql`) and run:

```
CREATE ROLE orbit LOGIN PASSWORD 'orbit' CREATEDB;
```

```
CREATE DATABASE orbithr OWNER orbit;
```

## 4. Backend (terminal 1)

```
cd backend
```

```
python -m venv .venv
```

Activate it. Mac or Linux:

```
source .venv/bin/activate
```

Windows PowerShell:

```
.venv\Scripts\Activate.ps1
```

```
pip install -r requirements.txt
```

Turn on local mode, in every new backend terminal. Mac or Linux:

```
export DJANGO_DEBUG=1
```

Windows PowerShell:

```
$env:DJANGO_DEBUG="1"
```

```
python manage.py migrate
```

```
python manage.py create_tenant acme "Acme Industries" --admin admin --password "Demo-Plant-2026!"
```

```
python manage.py seed_demo acme
```

```
python demo_data.py "Demo-Plant-2026!"
```

```
python manage.py runserver
```

If you already had a database from before, run this after `migrate` to refresh the built-in roles:

```
python manage.py sync_roles
```

## 5. Web app (terminal 2, from the `OrbitHR` folder)

```
cd web
```

```
npm install
```

```
npm run dev
```

## 6. Sign in
Open `http://localhost:5173`.

| Company code | Username | Password | Use it for |
| --- | --- | --- | --- |
| `acme` | `admin` | `Demo-Plant-2026!` | Everything except POSH |
| `acme` | `boss` | `Demo-Plant-2026!` | Approving what `admin` entered |
| `acme` | `committee` | `Demo-Plant-2026!` | POSH complaints |

## 7. Screens to check
Try each at full width and in a narrow window (or the browser's phone view).

- Approvals (as `boss`), Analytics
- Org chart, and an employee's Profile (leaving) and Payroll (loans) tabs
- Hiring, Training, Appraisal, Letters, POSH (as `committee`)
- Expenses, Payroll reports, a payroll run (changes since last month, bank, PF and ESI files)
- Payroll settings, Users and roles (limit a user to a plant), Account and security (top-right menu)

## 8. Device punches (optional)
Start Redis. In a backend terminal (with the environment active and `DJANGO_DEBUG` set):

```
python manage.py consume_punches
```

In another terminal, from the `OrbitHR` folder. Mac or Linux:

```
cd gateway && GATEWAY_DEVICE_TOKENS="acme/gate-1:local-test-token" REDIS_ADDR="localhost:6379" go run .
```

Windows PowerShell:

```
cd gateway; $env:GATEWAY_DEVICE_TOKENS="acme/gate-1:local-test-token"; $env:REDIS_ADDR="localhost:6379"; go run .
```

## 9. Show it to a friend on another laptop (free, demo only)
Your computer runs the app and a free Cloudflare "quick tunnel" gives it a public web address. Your friend just opens the link. No account is needed, and the link stops working when you close the tunnel. Use made-up data only.

1. Install `cloudflared` once (Windows: `winget install Cloudflare.cloudflared`; Mac: `brew install cloudflared`).
2. Start the backend with these set, in the backend terminal. Mac or Linux:

```
export DJANGO_DEBUG=1 DJANGO_ALLOWED_HOSTS=".trycloudflare.com,localhost,127.0.0.1" DJANGO_CSRF_TRUSTED_ORIGINS="https://*.trycloudflare.com"
```

Windows PowerShell:

```
$env:DJANGO_DEBUG="1"; $env:DJANGO_ALLOWED_HOSTS=".trycloudflare.com,localhost,127.0.0.1"; $env:DJANGO_CSRF_TRUSTED_ORIGINS="https://*.trycloudflare.com"
```

Then `python manage.py runserver` as before, and `npm run dev` in the web terminal.
3. In a third terminal:

```
cloudflared tunnel --url http://localhost:5173
```

4. It prints an address like `https://something-random.trycloudflare.com`. Send that to your friend and sign in with the demo company code `acme`.
5. Change the demo passwords first (anyone with the link can try to sign in), and press Ctrl+C in the tunnel terminal when you are done.

Your computer must stay on while your friend looks. For a link that stays up without your computer, you need a server (see the hosting notes in `PROJECT.md`).
