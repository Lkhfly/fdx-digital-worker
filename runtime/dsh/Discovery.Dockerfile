FROM python:3.12.15-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70
RUN python -m venv /opt/discovery && /opt/discovery/bin/pip install deepseek-harness-sdk==0.3.0rc2
ENV PATH=/opt/discovery/bin:$PATH DSH_HOME=/tmp/fdx-build-home
USER 65532:65532
