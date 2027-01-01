# Semaphore UI

[Semaphore UI](https://semaphoreui.com) runs Ansible playbooks from a web interface.
This app packages the official image with a pinned `ansible-core` and
[sops](https://getsops.io), and turns SSH host key checking on.

## Set up

1. Install the app, but don't start it yet.
2. On the **Configuration** tab, set `admin_password`, `public_url` and `ssh_known_hosts`.
3. Set up [NGINX](#nginx).
4. Start the app, open your `public_url` and log in.
5. Remove `admin_password` from the configuration. It is only used for the first start.

## Options

| Option | Description |
| --- | --- |
| `admin_username` | Login name of the first user. Only used for the first start. |
| `admin_email` | Email address of the first user. Only used for the first start. |
| `admin_password` | Password of the first user. Required for the first start, ignored afterwards. |
| `public_url` | The address you open in the browser, like `https://semaphore.example.com`. Has to be a host name of its own, without a path. With `https`, the session cookie is only sent over HTTPS. |
| `ssh_known_hosts` | The SSH host keys to trust, one `known_hosts` line per entry. |

```yaml
admin_username: admin
admin_email: admin@example.com
public_url: https://semaphore.example.com
ssh_known_hosts:
  - server.example.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA...
```

Change the password and add users in Semaphore itself.

## NGINX

The app has no port on the host. NGINX reaches it over the internal network of Home Assistant.

Home Assistant ingress is not supported. Ingress serves an app under a path that is different
for every installation, and Semaphore only works under one fixed address. It needs its own host name.

For the **NGINX Home Assistant SSL proxy** app, turn on `customize` in its configuration,
save this as `/share/nginx_proxy/semaphore.conf`, and restart it:

```nginx
server {
    listen 443 ssl;
    server_name semaphore.example.com;

    ssl_certificate /ssl/fullchain.pem;
    ssl_certificate_key /ssl/privkey.pem;

    # Look up the name for each request. With a fixed name, NGINX does not start
    # while Semaphore is stopped, and Home Assistant is unreachable too.
    resolver 127.0.0.11 valid=10s;
    set $semaphore 94ee2189-semaphore.local.hass.io;

    location / {
        proxy_pass http://$semaphore:3000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_read_timeout 1h;
        client_max_body_size 16m;
    }
}
```

The certificate has to cover the host name. `94ee2189` is the ID of this repository, and the same
for everyone who adds it as `https://github.com/jnull/hassio-addons`.

NGINX talks to the app over plain HTTP. Other apps on the same machine can reach it that way too,
so use a strong password.

To test without NGINX, set a host port on the **Configuration** tab, and remove it afterwards.
With an `https` address in `public_url`, you can't log in over that port.

## SSH host keys

A connection to a host without a matching entry in `ssh_known_hosts` is refused. This applies to
your servers and to the git server your playbooks come from. Restart the app after a change.

To get the line for a host, run this from a network you trust, and compare the fingerprint with
the one on the server:

```sh
ssh-keyscan -t ed25519 server.example.com | tee /dev/stderr | ssh-keygen -lf -
```

- Use the same name or address as in the inventory or the git URL.
- For a port other than 22, the name is `[server.example.com]:2222`.
- GitHub [publishes its host keys](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints).

This protects against a changed or unknown server, not against your own Semaphore users. Someone
who can edit a variable group, an inventory or a playbook can turn the check off for a task.

## Ansible

The app has `ansible-core` without the collections of the larger `ansible` package. List the
collections you use in `collections/requirements.yml` of the playbook repository, and Semaphore
installs them before each run.

To notice when the app and the playbook repository pin different versions, add this to the start
of a playbook:

```yaml
- name: Check the version of ansible-core
  hosts: localhost
  gather_facts: false
  tasks:
    - ansible.builtin.assert:
        that: ansible_version.full == "<the version this repository pins>"
        fail_msg: "This repository expects another version of ansible-core"
```

## sops

`sops` is available to every task and has built-in support for age keys. The separate `age`
command is not included.

Add the private key to a variable group in Semaphore, as a secret environment variable named
`SOPS_AGE_KEY`. Semaphore stores it encrypted.

## Back up and restore

Everything that matters is in `/data`, and part of every Home Assistant backup that includes this app:

| File | Contents |
| --- | --- |
| `/data/semaphore/database.sqlite` | Projects, users, history, and the encrypted credentials |
| `/data/keys.json` | The encryption keys for those credentials |
| `/data/options.json` | The configuration of the app |

**Each is useless without the other.** Without `keys.json`, the credentials in the database can't be
recovered. Someone who has both can read all of them, so turn on encryption for your backups, and
keep the encryption key somewhere else.

- **Back up:** go to **Settings** > **System** > **Backups** and include this app. The app stops
  during the backup, which also stops running tasks. Plan backups and scheduled tasks apart.
- **Restore:** restore the app from the backup. If it is not installed, this installs it as well.
  Then start it, log in, and run a task that uses a stored credential.

The app refuses to start when the database is there but `keys.json` is missing or damaged. Restore both from the same backup.

Cloned repositories are not in the backup. They are in `/tmp` and are removed when the app stops.
The same goes for Terraform and OpenTofu state, so use a remote backend for that.

## Security

- The server and all tasks run as user 1001, without capabilities and without a way to get them back.
- The app has no Supervisor API token, no mapped folders and no host network. The server
  and its tasks can't reach the Supervisor socket, which Home Assistant mounts into every app.
- An AppArmor profile limits which files the app can write.
- The start script runs as root, to write files the server must not change, such as the trusted host keys.

**Tasks run as the same user as the server.** A playbook that runs on `localhost` can read the
database and the encryption keys. Only run playbooks you trust, and only give people access who
may see every credential.

Images are signed. To check one:

```sh
cosign verify ghcr.io/jnull/semaphore:<version> \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity https://github.com/jnull/hassio-addons/.github/workflows/build-app.yaml@refs/heads/main
```

## Support

Report problems with this app in the [issues of this repository](https://github.com/jnull/hassio-addons/issues),
and problems with Semaphore itself [upstream](https://github.com/semaphoreui/semaphore/issues).

The app, Semaphore UI and its logo are available under the MIT license. The image also contains software
under other licenses, such as Ansible (GPL-3.0) and Terraform (BUSL-1.1).
