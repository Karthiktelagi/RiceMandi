FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# gettext provides msgfmt for compilemessages; libpq-dev for psycopg
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gettext \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY backend/ .

# Copy frontend assets (templates, static, locale) referenced by settings.py
# via FRONTEND_DIR = BASE_DIR.parent / "frontend"
COPY frontend/ ../frontend/

# Compile Kannada translations (.po -> .mo)
RUN python manage.py compilemessages --locale kn

# Collect static files into staticfiles/
RUN python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]