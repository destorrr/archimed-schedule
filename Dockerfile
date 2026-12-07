FROM node:22-bookworm-slim AS frontend
WORKDIR /assets
RUN npm pack --ignore-scripts bootstrap@5.3.8 htmx.org@2.0.4 @fontsource/inter@5.2.5 \
    && mkdir bootstrap htmx inter vendor \
    && tar -xzf bootstrap-5.3.8.tgz -C bootstrap --strip-components=1 \
    && tar -xzf htmx.org-2.0.4.tgz -C htmx --strip-components=1 \
    && tar -xzf fontsource-inter-5.2.5.tgz -C inter --strip-components=1 \
    && for subset in latin cyrillic; do for weight in 400 600 700; do cp inter/files/inter-$subset-$weight-normal.woff* vendor/ || exit 1; done; done \
    && cp inter/LICENSE vendor/inter-LICENSE.txt \
    && cp bootstrap/dist/css/bootstrap.min.css vendor/ \
    && cp htmx/dist/htmx.min.js vendor/ \
    && cp bootstrap/LICENSE vendor/bootstrap-LICENSE.txt \
    && cp htmx/LICENSE vendor/htmx-LICENSE.txt

FROM python:3.12-slim-bookworm AS demo
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system schedule \
    && useradd --system --gid schedule --no-create-home schedule
COPY app ./app
COPY --from=frontend /assets/vendor ./app/static/vendor
COPY integration ./integration
COPY migrations ./migrations
COPY alembic.ini .
USER schedule
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]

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

# Optional locally built image with an organization-specific root CA.
# Build secret is supplied by the operator; no CA file enters the build context.
FROM production AS production-ca
USER root
ARG MIS_CA_SHA256
RUN --mount=type=secret,id=mis_ca,required=true \
    test -n "$MIS_CA_SHA256" \
    && test "$(sha256sum /run/secrets/mis_ca | cut -d ' ' -f 1)" = "$MIS_CA_SHA256" \
    && test -s /run/secrets/mis_ca \
    && test "$(grep -c '^-----BEGIN CERTIFICATE-----$' /run/secrets/mis_ca)" = 1 \
    && ! grep -q 'PRIVATE KEY' /run/secrets/mis_ca \
    && openssl x509 -in /run/secrets/mis_ca -noout -checkend 0 \
    && openssl x509 -in /run/secrets/mis_ca -noout -ext basicConstraints | grep -q 'CA:TRUE' \
    && install -m 0644 /run/secrets/mis_ca /usr/local/share/ca-certificates/mis-root.crt \
    && update-ca-certificates
USER schedule

# Default docker build remains DEMO; production must be selected explicitly.
FROM demo AS default

