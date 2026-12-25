# SafeSpace — TIT POSH Reporting Portal

A Flask-based responsive website and installable Progressive Web App (PWA).

## Features
- Anonymous complaint form (does not request a name or email)
- CSRF-protected form and admin actions
- Admin login and complaint status management
- Responsive desktop/mobile interface
- PWA manifest, install prompt, icons, and offline fallback
- Health endpoint at `/health`
- Configurable SQLite location for persistent hosting storage

## Run locally (Windows PowerShell)
1. Open PowerShell in this project folder.
2. Create and activate a virtual environment:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Create a `.env` file based on `.env.example` and set a new `SECRET_KEY`, `ADMIN_USERNAME`, and `ADMIN_PASSWORD_HASH`.
4. Start the app:
   ```powershell
   python app.py
   ```
5. Visit `http://127.0.0.1:5000`.

## Create an admin password hash
Run this locally and enter a new password when prompted:
```powershell
python -c "from getpass import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass('New admin password: ')))"
```
Copy the output into `ADMIN_PASSWORD_HASH` in `.env` or the hosting environment. Do not commit `.env`.

## Deploy to Render (outline)
- Create a new Web Service from the project repository.
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Set environment variables: `FLASK_ENV=production`, `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`.
- Attach a persistent disk mounted at `/var/data` and set `DATABASE_PATH=/var/data/database.db`.
- Use HTTPS (provided by the hosting platform) and test `/health` after deployment.

**Important:** SQLite data stored on an ephemeral filesystem can be lost on redeploy/restart. Use the persistent disk setting above, or migrate to managed PostgreSQL for a multi-instance production deployment. A PWA cannot guarantee the server is always available; complaint submission requires a live network connection. The offline page clearly indicates when the server cannot be reached.

## Privacy and safety notes
- This is a student demonstration project, not a certified or legally compliant POSH case-management service.
- Do not use it for real sensitive complaints without a formal security, privacy, legal, access-control, backup, and incident-response review.
- The form does not ask for a name or email, but server/hosting logs may record technical metadata such as IP addresses. Do not describe this as complete anonymity.
- Do not place real complaint data in a public repository or demo environment.
