# Semaphore UI

Run Ansible playbooks from a web interface, on a schedule or by hand.

- The official [Semaphore UI](https://semaphoreui.com) image, with a pinned `ansible-core` and sops
- SSH host key checking is on, for your servers and for git
- Runs as an unprivileged user, without access to the Supervisor or your Home Assistant files
- Served by NGINX on a host name of its own, without a port on the host

Semaphore needs a reverse proxy. It does not work with Home Assistant ingress. The documentation
has the steps for the NGINX app.
