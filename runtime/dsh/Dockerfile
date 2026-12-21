FROM node:24.18.0-bookworm-slim@sha256:6f7b03f7c2c8e2e784dcf9295400527b9b1270fd37b7e9a7285cf83b6951452d AS node
RUN npm install --prefix /opt/pnpm --no-audit --no-fund pnpm@11.16.0

FROM python:3.12.15-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70 AS build
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /opt/pnpm /opt/pnpm
ENV PATH=/opt/sdk/bin:/opt/pnpm/node_modules/.bin:$PATH PYTHONDONTWRITEBYTECODE=1
COPY requirements.lock /opt/requirements.lock
RUN python -m venv /opt/sdk && pip install --no-cache-dir --require-hashes -r /opt/requirements.lock
WORKDIR /opt/fdx-bundle
COPY plugin/ ./
RUN pnpm install --frozen-lockfile && pnpm build && pnpm pack --pack-destination /opt/packed && \
    tar -tzf /opt/packed/fdx-procurement-tools-1.0.0.tgz > /opt/packed/contents && \
    grep -Fx package/dist/index.js /opt/packed/contents && grep -Fx package/cordis.patch.yml /opt/packed/contents
ENV DSH_HOME=/opt/fdx-home-template
RUN dsh --profile sdk-minimal --dump-default-config > /opt/default.yml && \
    dsh plugin --profile sdk-minimal add link:/opt/fdx-bundle && \
    ln -sfn /opt/fdx-bundle /opt/fdx-home-template/profiles/sdk-minimal/node_modules/@fdx/procurement-tools
COPY reviewed.patch.yml /opt/fdx-home-template/profiles/sdk-minimal/cordis.patch.yml
RUN dsh --profile sdk-minimal --dump-config > /opt/resolved.yml

FROM python:3.12.15-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70
ENV PATH=/opt/sdk/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp DSH_HOME=/tmp/dsh
COPY --from=build /opt/sdk /opt/sdk
COPY --from=build --chown=65532:65532 /opt/fdx-home-template /opt/fdx-home-template
COPY --from=build /opt/fdx-bundle /opt/fdx-bundle
COPY --from=build /opt/packed /opt/packed
COPY --from=build /opt/resolved.yml /opt/resolved.yml
COPY --chmod=0644 runner.py /opt/runner.py
USER 65532:65532
WORKDIR /tmp
CMD ["python", "/opt/runner.py"]
