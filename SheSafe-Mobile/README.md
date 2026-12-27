# SheSafe 5.0 — Women's Safety Application

Full-stack women's safety platform combining a **Django web & REST API backend** (`SheSafe-Mobile/SheSafe`) with a **React Native / Expo mobile application** (`SheSafe-Mobile`).

## Features

- **Token-Authenticated Mobile API**: Secure opaque Bearer tokens (SHA-256 hashed in DB) stored on-device via `expo-secure-store`.
- **Emergency SOS**: Requests foreground GPS permission safely, logs SOS events with coordinate validation & duplicate-submission protection, provides direct calling (`tel:`) and SMS composer (`expo-sms` / `sms:`).
  - *Important honesty note*: Opening the SMS composer does **not** confirm that a message was sent or delivered. Automatic background SMS dispatch requires configuring an external provider (e.g., Twilio).
- **Trusted Contacts (Guardians)**: Full add, edit, set-primary, delete, and call functionality synced across web and mobile with shared relationship choices.
- **Safety Check-In**: Server-synced countdown timer (`active`, `completed`, `expired`, `cancelled`) with background-resume sync.
  - *Important honesty note*: Check-in expiry is tracked on the server and device. Missed check-ins do **not** automatically call or text emergency services without an external dispatch gateway.
- **Incident / Safety Reports**: Validated report submission with owner-only evidence uploads (`.jpg`, `.jpeg`, `.png`, `.webp`, `.pdf`, `.txt`, max 5 MB).
- **Emergency Helplines & Guides**: Direct dials for 112, 181, 100, and 1091 plus practical safety guides.

## 1. Run the Django Backend

```powershell
# From repository root
python -m pip install -r requirements.txt

# Copy .env.example to .env and review values
copy .env.example SheSafe-Mobile\SheSafe\.env

# Run migrations and start dev server
cd SheSafe-Mobile\SheSafe
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

## 2. Run the React Native / Expo Mobile App

```powershell
cd SheSafe-Mobile
npm install

# Copy .env.example to .env and set EXPO_PUBLIC_API_URL
copy .env.example .env
# Android Emulator: http://10.0.2.2:8000
# Physical phone on same Wi-Fi: http://<YOUR_PC_LAN_IP>:8000
# Production (HTTPS required): https://<your-domain>

npx expo start
```

## 3. API Documentation

See [API_DOCS.md](../API_DOCS.md) for all endpoints, payloads, authentication headers, and status codes.

## 4. Production Deployment

- Root `Procfile`, `build.sh`, and `render.yaml` target `SheSafe-Mobile/SheSafe`.
- Set `DEBUG=False`, a strong `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`, and `DATABASE_URL` (PostgreSQL).
- Production enforces HTTPS (`SECURE_SSL_REDIRECT=True`, secure cookies, HSTS).
- Configure `EXPO_PUBLIC_API_URL=https://<your-domain>` in EAS Build profiles before building release binaries.
