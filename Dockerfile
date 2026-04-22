# syntax=docker/dockerfile:1
#
# Dockerfile for the FINd Image Hashing API.
#
# Build:
#     docker build -t findlib-api .
#
# Run:
#     docker run --rm -p 8945:8945 findlib-api
#
# Once running, the /compare endpoint is reachable at
#     http://127.0.0.1:8945/compare
# and will accept two image uploads as shown in the README.

# ---------------------------------------------------------------------
# Base image
# ---------------------------------------------------------------------
# We use the official slim Python image: small (~45 MB) 
FROM python:3.11-slim

# ---------------------------------------------------------------------
# System dependencies
# ---------------------------------------------------------------------
# Pillow needs a few system libraries to decode common image formats
# (JPEG, PNG). apt-get is cleaned up in the same layer to keep the
# image small.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libjpeg62-turbo \
        zlib1g \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------
# Python dependencies
# ---------------------------------------------------------------------
# We copy requirements.txt *before* the source tree so that Docker can
# cache the expensive pip install step: rebuilds triggered by source
# changes skip straight to the COPY line below.
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# ---------------------------------------------------------------------
# Application code
# ---------------------------------------------------------------------
COPY findlib/ ./findlib/
COPY api/     ./api/

# ---------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------
# The container exposes port 8945. ``--host 0.0.0.0`` is required inside
# Docker so the server accepts connections from outside the container.
EXPOSE 8945
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8945"]