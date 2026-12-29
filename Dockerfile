FROM node:22-slim AS web
WORKDIR /app/dashboard
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
COPY backend-simulator/auragrid /app/backend-simulator/auragrid
COPY dashboard/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app/backend-simulator
COPY backend-simulator/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend-simulator/ ./
COPY --from=web /app/dashboard/dist /app/dashboard/dist
ENV PYTHONUNBUFFERED=1
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
