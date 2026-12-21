FROM python:3.12-slim

WORKDIR /app

COPY server/requirements.txt ./server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt

COPY server ./server
COPY ai_anti_cheat ./ai_anti_cheat
COPY dwh_etl ./dwh_etl
COPY src/ai/__init__.py ./src/ai/__init__.py
COPY src/ai/evaluator.py ./src/ai/evaluator.py
COPY src/core/__init__.py ./src/core/__init__.py
COPY src/core/constants.py ./src/core/constants.py

ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn server.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
