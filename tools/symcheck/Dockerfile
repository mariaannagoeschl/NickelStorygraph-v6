FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends binutils-multiarch zstd e2fsprogs unzip curl ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pytest==8.3.4

WORKDIR /src
