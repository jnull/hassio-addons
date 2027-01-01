# Home Assistant apps by jnull

[![Open your Home Assistant instance and show the add app repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjnull%2Fhassio-addons)

| App | Description | Architectures |
| --- | --- | --- |
| [Semaphore UI](./semaphore) | Run Ansible playbooks from a web interface | aarch64, amd64 |
| [Telegraf](./telegraf) | No longer maintained, and no new versions are built | |

## Development

Every app has a folder, and a small workflow in `.github/workflows` that calls `build-app.yaml`.
That workflow lints the app, builds it for each architecture and runs `tests/<app>/test_app.py`
against the image, with the AppArmor profile of the app. After a merge to `main` it publishes and
signs the image, if `version` in `config.yaml` is new.

To run the tests yourself, with Docker and openssl:

```sh
docker build -t semaphore:test semaphore
IMAGE=semaphore:test python3 -m unittest -v tests/semaphore/test_app.py
```

Renovate opens pull requests for new versions and raises the version of the app. Nothing is merged
automatically. Add a line to `CHANGELOG.md` before you merge, because Home Assistant shows it with the update.

`semaphore/requirements.txt` is made from `requirements.in`. To change it, run this in the
`semaphore` folder with the Python version of the image:

```sh
pip-compile --generate-hashes --output-file=requirements.txt --strip-extras requirements.in
```
