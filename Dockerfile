FROM python:3.12-slim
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
