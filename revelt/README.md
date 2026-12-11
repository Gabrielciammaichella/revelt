# Revelt

Plataforma de inversión en ARS. Django 5 + Postgres + Gunicorn + Nginx.

## Desarrollo local en Windows (PowerShell)

Abrí la carpeta que contiene `manage.py` en VS Code y ejecutá en la terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

El ZIP ya incluye `.env`. Para desarrollo local, usá `DEBUG=1`, `ALLOWED_HOSTS=127.0.0.1,localhost` y dejá `POSTGRES_DB` vacío si vas a usar SQLite. Luego:

```powershell
python manage.py migrate
python manage.py runserver
```

Abrí `http://127.0.0.1:8000/`. Si PowerShell bloquea la activación, podés ejecutar los comandos con `.\.venv\Scripts\python.exe` desde la carpeta del proyecto, sin activar el entorno.

## Instalación en Ubuntu 24.04

```bash
adduser revelt
usermod -aG www-data revelt
apt update && apt install -y python3-venv python3-pip postgresql nginx certbot python3-certbot-nginx

sudo -u postgres psql -c "CREATE USER revelt WITH PASSWORD 'clave-fuerte';"
sudo -u postgres psql -c "CREATE DATABASE revelt OWNER revelt;"

mkdir -p /var/www/revelt && cd /var/www/revelt
# subí acá todos los archivos del proyecto

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(64))"   # pegar en SECRET_KEY
nano .env

chmod 600 .env
mkdir -p media staticfiles
chown -R revelt:www-data /var/www/revelt

python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser

cp deploy/gunicorn.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now gunicorn

cp deploy/nginx.conf /etc/nginx/sites-available/revelt
ln -s /etc/nginx/sites-available/revelt /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

certbot --nginx -d tudominio.com -d www.tudominio.com
ufw allow OpenSSH && ufw allow 'Nginx Full' && ufw enable
Uso
App: https://tudominio.com/
Panel admin: https://tudominio.com/admin/
QR: reemplazar el bloque en wallet/templates/wallet/app.html por la imagen
WhatsApp: cambiar el número en el href del botón
Pendiente antes de producción
django-axes para rate limiting en login
Backups diarios de Postgres con pg_dump a cron
Mercado Pago para acreditar depósitos automáticamente
---

Con esto podés crear la estructura con `mkdir -p revelt wallet/migrations wallet/templates/wallet wallet/static/wallet deploy` y pegar cada archivo. Si preferís, el próximo paso puede ser un `bootstrap.sh` que arme todo de una sola pasada.
