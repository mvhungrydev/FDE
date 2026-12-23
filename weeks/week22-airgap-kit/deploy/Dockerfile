# syntax=docker/dockerfile:1.7
# Build an image of P3 with no network during the build: everything comes from the bundle.
#
#   airgap build pylock.toml --python 3.12 --os rhel9 --out bundle --tar   (connected side)
#   docker build --build-arg BASE_IMAGE=registry.corp/ubi9/python-312 -t triage:0.1.0 .
#
# BASE_IMAGE must be an image your site already mirrors, with the same Python version and
# glibc as the bundle's target (here: Python 3.12 on RHEL 9).
ARG BASE_IMAGE=registry.access.redhat.com/ubi9/python-312

FROM ${BASE_IMAGE} AS verify
USER 0
COPY bundle.tar.gz /tmp/
# --network=none: if anything in here tries to download, the build fails. That is the test.
RUN --network=none tar -xzf /tmp/bundle.tar.gz -C /tmp \
    && cd /tmp/bundle && sha256sum --check --quiet SHA256SUMS

FROM ${BASE_IMAGE}
USER 0
COPY --from=verify /tmp/bundle /tmp/bundle
RUN --network=none PYTHON=python3.12 /tmp/bundle/install.sh /opt/triage/venv \
    && rm -rf /tmp/bundle
COPY data /opt/triage/data
ENV TRIAGE_DATA=/opt/triage/data \
    SHIPFAST_DATA=/opt/triage/data \
    PATH=/opt/triage/venv/bin:$PATH
USER 1001
ENTRYPOINT ["triage"]
CMD ["queue", "--baseline", "--limit", "5"]
