# Roshe Logistics System (Django)

Roshe Logistics System is a Django 4.2 web application for managing clients, cargo/loadings, transits, payments, container returns, reports (PDF), and audit logs.

For new FCL quotations, loadings, and invoices, enter **Freight Charges (Incl. PVOC) - USD** per container. The entered rate already includes PVOC; it is multiplied by the applicable container quantity without adding a separate PVOC or documentation/handling fee. Existing FCL records retain their original billing terms. LCL PVOC and documentation/handling fees, and air cargo handling fees, are unchanged.

## Deploy on cPanel (Python App)

### 1) Upload project files
Upload the following into your Python App **application root** (not inside `public_html`):

- `manage.py`
- `requirements.txt`
- `roshe_logistics/`
- `logistics/`
- `.env` (or configure environment variables in cPanel)
- `passenger_wsgi.py`

### 2) Create the Python App
In cPanel:

- Setup Python App → Create Application
- Choose Python 3.11+ (or closest available)
- Set the **Application root** to the folder you uploaded

### 3) Configure environment
Set environment variables in cPanel **or** place a `.env` file in the application root.

Minimum required:

- `SECRET_KEY`
- `DEBUG=False`
- `ALLOWED_HOSTS=your-domain.com,www.your-domain.com`
- `CSRF_TRUSTED_ORIGINS=https://your-domain.com,https://www.your-domain.com`

#### Move from roshe.devtownhosting.com to app.roshegroup.com (separate cPanel accounts)

The old and new hostnames are in different cPanel accounts. Deploy a separate copy of the application and migrate a production database backup; do not assume that either account can access the other's application root or database.

1. On the old cPanel account, back up the production database and application configuration. Identify the actual database engine and preserve the existing `SECRET_KEY` securely; do not commit it to Git. Keep the old site live while preparing the new account.
2. On the `roshegroup.com` cPanel account, add `app.roshegroup.com`, enable HTTPS, and create a separate Python application. If DNS is managed elsewhere, point the subdomain to the new hosting account using the DNS records supplied by that provider.
3. Deploy the same application version to the new account and restore the production backup into its own database. If production uses PostgreSQL, restore it into the new PostgreSQL database and set the new account's `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`. Do not reuse the old account's database credentials. Keep the existing `SECRET_KEY` so signed links and sessions remain compatible.
4. In the new account, set `ALLOWED_HOSTS=app.roshegroup.com` and `CSRF_TRUSTED_ORIGINS=https://app.roshegroup.com`; keep `DEBUG=False`. The old account can keep its existing hostname settings until cutover. If a proxy terminates HTTPS, configure `SECURE_PROXY_SSL_HEADER` only if the proxy reliably sets the header.
5. Run `python manage.py migrate` and `python manage.py collectstatic --noinput` in the new application, then restart it. Test login, existing records, quotation/invoice/receipt PDFs, and email or WhatsApp links from the new hostname before directing users there.
6. Before cutover, pause writes on the old application and take a final backup. Restore any changes made after the initial backup into the new database (or use a controlled final restore), then switch users to the new hostname. Verify the new site before retiring the old one.
7. If you control the old cPanel account, configure a permanent redirect from `roshe.devtownhosting.com` to `https://app.roshegroup.com` there, preserving paths and query strings. Keep it active for a transition period so old bookmarks and links continue to work.

Database (example for Postgres):

- `DB_ENGINE=postgresql`
- `DB_HOST=...`
- `DB_PORT=5432`
- `DB_NAME=...`
- `DB_USER=...`
- `DB_PASSWORD=...`

Login security:

- Configure SMTP if you want email features (invoice/receipt emails, etc).

SMTP troubleshooting (cPanel):

- If you see `OSError: [Errno 99] Cannot assign requested address` while sending mail, your host may have broken IPv6.
- Set `EMAIL_PREFER_IPV4=True` to force SMTP connections to use IPv4 first.

### 4) Install requirements
In the cPanel Python App UI (or via SSH/terminal):

- Install from `requirements.txt`

Note: PDF branding (logo inside generated invoices/receipts/quotations) requires `svglib` (included in `requirements.txt`). If the logo is missing on PDFs but the blue square shows, it usually means the server environment didn't install `svglib` successfully.

### 5) Run migrations + create admin
From the application root:

- `python manage.py migrate`
- `python manage.py createsuperuser`

### 6) Static files
Collect static files:

- `python manage.py collectstatic --noinput`

Quick verification after deploy:
- Open `https://your-domain.com/static/images/roshe_logo.svg` in a browser to confirm the logo asset is served.

## Local development

- `python -m venv .venv`
- `pip install -r requirements.txt`
- Create a `.env.local` for local settings (see `.env.example`).
   - Use `DB_ENGINE=sqlite` locally.
   - Keep `.env` for cPanel/production Postgres settings.
- `python manage.py migrate`
- `python manage.py runserver`
- **Python 3.9+** ([Download](https://www.python.org/downloads/))
- **pip** (comes with Python)

### Quick Start (Recommended)

**Option 1: Interactive Setup with Feature Selection**
```bash
setup_interactive.bat
```

This interactive wizard allows you to:
- Choose which features to install
- Select optional modules
- Install Roshe Logistics logo & branding
- Create desktop shortcut
- Create admin account

**Option 2: Automatic Setup (All Features)**
```bash
setup.bat
```

### Manual Installation

**Step 1: Install Dependencies**
```bash
pip install -r requirements.txt
```

**Step 2: Install Optional Logo & Branding**
```bash
python install_logo.py
```

**Step 3: Initialize Database**
```bash
python manage.py migrate
```

**Step 4: Create Admin Account**
```bash
python manage.py createsuperuser
```

### Zero-IT Offline Installer (Flash Drive)

Build once on your machine, then copy a simple folder to a flash drive:

```bash
pyinstaller --clean roshe_logistics.spec
pyinstaller --clean first_run_setup.spec
```

Copy the contents of `dist/RosheLogistics/` plus `dist/FirstRunSetup/FirstRunSetup.exe` onto the drive. Tell the recipient to double-click **FirstRunSetup.exe**, enter the first admin’s username/email/password, and then use **RosheLogistics.exe** going forward. No internet connection or Python installation is required on their computer.

### Feature Selection Details

**Core Features (Always Installed)**
- ✅ Client Management
- ✅ Cargo/Loading Management
- ✅ Transit Management
- ✅ Payment Management
- ✅ Container Returns

**Optional Features (Choose During Setup)**
- 📊 Audit Logging & Activity Tracking
- 📈 Reports Dashboard
- 📄 CSV Export
- 🎨 Roshe Logistics Logo & Branding
- 🔗 Desktop Shortcut

## 🖥️ Running the Application

### Quick Launch
```bash
python run.py
```

### Or use the desktop shortcut (if created during setup)
Double-click "Roshe Logistics Portal" shortcut on your desktop

### Development Mode
```bash
python desktop_app.py
```

This launches the application in a PyWebView window. The application runs on `http://127.0.0.1:8000` and opens automatically.

### Option B: Web Mode (Browser)

```bash
python manage.py runserver
```

Then open your browser and navigate to: `http://127.0.0.1:8000/login/`

### Login
- **Username**: The superuser username you created
- **Password**: The superuser password you created

## 📦 Building Windows .exe

### Prerequisites for Building
```bash
pip install pyinstaller
```

### Build Steps

1. **Prepare the build environment:**
   ```bash
   python manage.py collectstatic --noinput
   ```

2. **Create the executable:**
   ```bash
   pyinstaller roshe_logistics.spec
   ```

3. **Find your .exe:**
   The executable will be in `dist/RosheLogistics.exe`

4. **Optional: Create installer using NSIS**
   - Install NSIS from https://nsis.sourceforge.io/
   - Create a .nsi script for a full installer

### Distribution

The built `.exe` can be:
- Shared directly with users
- Run on any Windows 10+ computer
- Installed on multiple computers
- Operates completely offline after initial setup

## 📊 Module Descriptions

### Client Management
- Add and manage client information
- Track contact persons and addresses
- View all associated shipments
- Add/edit/delete client records (admin only)

### Cargo/Loading Management
- Create loading records with cargo details
- Track container numbers and weights
- Manage origin and destination information
- Link cargo to clients

### Transit Management
- Record vessel information
- Track boarding dates and ETAs
- Monitor shipment status (Awaiting, In Transit, Arrived)
- Update transit information

### Payment Management
- Record payment details
- Track amounts charged and paid
- Calculate outstanding balances (automatic)
- Export payment reports
- Filter by payment status

### Container Returns
- Record container returns
- Track container condition (Good, Damaged, Missing)
- Monitor return status
- Manage return remarks

### Reports & Exports
- **Client Report**: All clients and their details
- **Shipment Report**: Complete cargo information
- **Payment Report**: Payment summaries and balances
- **Container Report**: Container return history

All reports can be exported as CSV for use in Excel or other tools.

## 🔒 Security & Permissions

### Role-Based Access Control

**Superuser Can:**
- ✅ Create all records
- ✅ Edit all records
- ✅ Delete records
- ✅ Create and manage users
- ✅ View audit logs
- ✅ Access admin panel

**Data Entry User Can:**
- ✅ View all records
- ✅ Add new records
- ❌ Edit records (except in audit)
- ❌ Delete records
- ❌ Manage users
- ❌ Access audit logs

### Audit Logging
Every action (create, update, delete) is logged with:
- User who performed the action
- Timestamp
- Record type and ID
- Action type
- Changes made

Access via: **Dashboard → Audit Logs** (Admin Only)

## 📝 Database Models

### CustomUser
- Username, email, password
- First/last name, phone
- Role (superuser/data_entry)
- Created timestamp

### Client
- Client ID (unique)
- Name, contact person
- Phone, address
- Date registered
- Remarks

### Loading
- Loading ID (unique)
- Client (foreign key)
- Loading date, item description
- Weight (KG), container number
- Origin, destination

### Transit
- Loading (one-to-one)
- Vessel name
- Boarding date, ETA Kampala
- Status (awaiting/in_transit/arrived)
- Remarks

### Payment
- Loading (one-to-one)
- Amount charged, amount paid
- Balance (calculated automatically)
- Payment date, payment method
- Receipt number

### ContainerReturn
- Container number
- Loading (foreign key)
- Return date, condition
- Status, remarks

### AuditLog
- User, model type, action
- Object ID, object string
- Changes (JSON)
- Timestamp

## 🛠️ Troubleshooting

### Issue: Database locked error
**Solution:** Close all instances of the application and try again

### Issue: Port 8000 already in use
**Solution:** Change the port in desktop_app.py:
```python
sys.argv = ['manage.py', 'runserver', '127.0.0.1:8001']
```

### Issue: Missing migrations
**Solution:** Run `python manage.py migrate`

### Issue: Static files not loading
**Solution:** Run `python manage.py collectstatic --noinput`

## 📧 Support

**Roshe Logistics Contact Information:**
- Phone: +256 788 239000 | +8613416137544
- Email: info@roshegroup.com | roshegroup@gmail.com
- Address: Plot 13 Mukwano Courts, Buganda Road, floor 2 Room 201–202 I

## 📄 License & Copyright

© 2025 Roshe Logistics. All Rights Reserved.

This system is proprietary and confidential. Unauthorized distribution is prohibited.

## 🎨 Brand Colors

- **Primary:** Dark Blue (#003366)
- **Secondary:** Yellow (#FFD700)
- **Background:** Light Gray (#F5F5F5)

## ✅ Checklist for Deployment

- [ ] Install Python 3.9+
- [ ] Install dependencies: `pip install -r requirements.txt`
- [ ] Run migrations: `python manage.py migrate`
- [ ] Create superuser: `python manage.py createsuperuser`
- [ ] Test application: `python desktop_app.py`
- [ ] Build executable: `pyinstaller roshe_logistics.spec`
- [ ] Test .exe file on target computers
- [ ] Distribute to users

## 🔄 Version History

**Version 1.0.0** - December 2025
- Initial release
- Complete offline functionality
- All core modules implemented
- CSV export capability
- Role-based access control
- Audit logging system

