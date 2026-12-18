FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY service/backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY core core
COPY exp exp
COPY service/__init__.py service/__init__.py
COPY service/backend service/backend

EXPOSE 8011
HEALTHCHECK --interval=5s --timeout=3s --start-period=10s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8011/api/health').close()"]
CMD ["uvicorn", "service.backend.main:app", "--host", "0.0.0.0", "--port", "8011"]
