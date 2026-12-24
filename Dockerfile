# One image: the built frontend, served by the FastAPI backend.

FROM node:24-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/pyproject.toml backend/requirements.lock ./
COPY backend/app ./app
COPY backend/data ./data
RUN pip install --no-cache-dir -c requirements.lock -e .
# PVGIS data for the cities in the form, so that they answer at once. The free host
# clears files written while running, but not the ones that come with the image.
RUN python -m app.precache
COPY --from=frontend /build/dist /srv/frontend/dist
RUN useradd --no-create-home helios && chown -R helios .cache
USER helios
EXPOSE 8000
# The host chooses the port through PORT.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
