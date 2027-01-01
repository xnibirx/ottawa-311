FROM python:3.12-slim
WORKDIR /app
# The AI search packages are left out: they are very large and loading doesn't need them.
RUN pip install --no-cache-dir "psycopg[binary]==3.3.11" python-dotenv==1.2.5 pytest==9.2.0
COPY . .
CMD ["python", "-m", "src.load", "data/requests_2025.csv", "data/requests_2026.csv"]
