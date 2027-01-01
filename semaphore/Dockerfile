# The sops binary in this image is the one from the GitHub release. The digest
# covers both architectures, so it replaces a checksum per architecture.
FROM ghcr.io/getsops/sops:v3.13.3-alpine@sha256:ae501277bf742f1662e0f881f43dd8fd6798b489a8058e921dbf6cda597140ea AS sops

FROM docker.io/semaphoreui/semaphore:v2.20.26@sha256:354676eb4ccf7e0cf136a68bbe59d1bce1dce63d286af84cb212177eecb6e33e

# semaphore-start needs root to write files the server must not change. It
# drops to user 1001 before it starts the server.
# hadolint ignore=DL3002
USER 0

COPY --from=sops /usr/local/bin/sops /usr/local/bin/sops
COPY requirements.txt /opt/ansible/requirements.txt

# Replace the Ansible of the official image with the locked version. Nothing is
# compiled and nothing is installed without a matching hash.
RUN rm -rf /opt/semaphore \
    && python3 -m venv --without-pip /opt/ansible \
    && /usr/bin/pip3 --python /opt/ansible/bin/python install \
        --no-cache-dir --only-binary :all: --require-hashes \
        -r /opt/ansible/requirements.txt \
    && addgroup -g 1001 semaphore \
    && chown root:root /etc/ansible /etc/ansible/ansible.cfg

# Set the modes here, so they don't depend on how the repository was checked out.
# ssh refuses a configuration file that others can write to.
COPY --chmod=0644 rootfs/etc/ansible/ansible.cfg /etc/ansible/ansible.cfg
COPY --chmod=0644 rootfs/etc/ssh/ssh_config.d/semaphore.conf /etc/ssh/ssh_config.d/semaphore.conf
COPY --chmod=0755 rootfs/usr/local/bin/semaphore-start /usr/local/bin/semaphore-start

ENV ANSIBLE_VERSION="" \
    VIRTUAL_ENV=/opt/ansible \
    PATH=/opt/ansible/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# Semaphore exits with 143 on a normal stop. Report that as success.
ENTRYPOINT ["/sbin/tini", "-e", "143", "--", "/usr/local/bin/semaphore-start"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=5 \
    CMD ["curl", "-fsS", "-o", "/dev/null", "http://127.0.0.1:3000/api/ping"]

LABEL \
    org.opencontainers.image.title="Semaphore UI for Home Assistant" \
    org.opencontainers.image.description="Run Ansible playbooks from a web interface" \
    org.opencontainers.image.source="https://github.com/jnull/hassio-addons" \
    org.opencontainers.image.url="https://github.com/jnull/hassio-addons/tree/main/semaphore" \
    org.opencontainers.image.vendor="jnull" \
    org.opencontainers.image.licenses="MIT"
