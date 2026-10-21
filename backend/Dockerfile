FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . ./

# This image runs Django's development server and is for local development only.
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

