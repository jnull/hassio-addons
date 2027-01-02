# Home Assistant apps by jnull

[![Tests of Semaphore UI][tests]](https://github.com/jnull/hassio-addons/actions/workflows/semaphore.yaml)
[![License][license]](./LICENSE)

[![Open your Home Assistant instance and show the add app repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjnull%2Fhassio-addons)

Or add `https://github.com/jnull/hassio-addons` as a repository in the app store of Home Assistant.

## Apps

### [Semaphore UI](./semaphore)

![App version][semaphore-version] ![Stage][semaphore-stage] ![Architectures][semaphore-arch]

Run Ansible playbooks from a web interface.
[Documentation](./semaphore/DOCS.md) · [Changelog](./semaphore/CHANGELOG.md)

### [Telegraf](./telegraf)

No longer maintained, and no new versions are built.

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
automatically. After the merge, `changelog.yaml` adds the new versions to `CHANGELOG.md`, which
Home Assistant shows with the update. For your own changes, raise the version and write the entry yourself.

`semaphore/requirements.txt` is made from `requirements.in`. To change it, run this in the
`semaphore` folder with the Python version of the image:

```sh
pip-compile --generate-hashes --output-file=requirements.txt --strip-extras requirements.in
```

[tests]: https://img.shields.io/github/actions/workflow/status/jnull/hassio-addons/semaphore.yaml?branch=main&label=tests
[license]: https://img.shields.io/github/license/jnull/hassio-addons
[semaphore-version]: https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2Fconfig.yaml&query=%24.version&label=version
[semaphore-stage]: https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2Fconfig.yaml&query=%24.stage&label=stage&color=orange
[semaphore-arch]: https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjnull%2Fhassio-addons%2Fmain%2Fsemaphore%2Fconfig.yaml&query=%24.arch&label=arch&color=green
