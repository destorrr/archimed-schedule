FROM python:3.12-slim-bookworm AS demo
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system schedule \
    && useradd --system --gid schedule --no-create-home schedule
COPY app ./app
COPY integration ./integration
COPY migrations ./migrations
COPY alembic.ini .
USER schedule
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM demo AS production
USER root
ARG ACCEPT_ODBC_EULA=N
COPY requirements-pilot.txt .
RUN test "$ACCEPT_ODBC_EULA" = Y \
    && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl libgssapi-krb5-2 \
    && curl --fail --silent --show-error --location https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb -o /tmp/microsoft-prod.deb \
    && dpkg -i /tmp/microsoft-prod.deb \
    && rm /tmp/microsoft-prod.deb \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc \
    && pip install --no-cache-dir -r requirements-pilot.txt \
    && rm -rf /var/lib/apt/lists/*
USER schedule

# Default docker build remains DEMO; production must be selected explicitly.
FROM demo AS default

