# Semaphore UI

![App version][version] ![Stage][stage] ![Architectures][arch]

![Semaphore UI version][semaphore] ![ansible-core version][ansible] ![sops version][sops]

Run Ansible playbooks from a web interface, on a schedule or by hand.

- The official [Semaphore UI](https://semaphoreui.com) image, with a pinned `ansible-core` and [sops](https://getsops.io)
- SSH host key checking is on, for your servers and for git
- Runs as an unprivileged user, without access to the Supervisor or your Home Assistant files
- Served by NGINX on a host name of its own, without a port on the host

## Before you install

Semaphore needs a reverse proxy and a host name of its own. It does not work with Home Assistant ingress.

The **Documentation** tab has the setup, including the configuration for the NGINX app.
On GitHub, it is in [DOCS.md](https://github.com/jnull/hassio-addons/blob/main/semaphore/DOCS.md).

[version]: https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2Fconfig.yaml&query=%24.version&label=version
[stage]: https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2Fconfig.yaml&query=%24.stage&label=stage&color=orange
[arch]: https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2Fconfig.yaml&query=%24.arch&label=arch&color=green
[semaphore]: https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2FDockerfile&search=semaphoreui%2Fsemaphore%3Av%28%5B0-9.%5D%2B%29&replace=%241&label=Semaphore%20UI
[ansible]: https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2Frequirements.in&search=ansible-core%3D%3D%28%5B0-9.%5D%2B%29&replace=%241&label=ansible-core
[sops]: https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2FDockerfile&search=getsops%2Fsops%3Av%28%5B0-9.%5D%2B%29&replace=%241&label=sops
