"""End-to-end tests for the Semaphore app, against a built image.

    IMAGE=<image> python3 -m unittest -v tests/semaphore/test_app.py

Needs Docker and openssl. Optional settings:
  DOCKER            the container command, like "podman" (default: docker)
  APPARMOR_PROFILE  name of a loaded AppArmor profile to run the app with
"""

import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

DOCKER = os.environ.get("DOCKER", "docker")
IMAGE = os.environ["IMAGE"]
APPARMOR_PROFILE = os.environ.get("APPARMOR_PROFILE")
NGINX = "docker.io/library/nginx:1.31.11-alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8"

APP_DIR = Path(__file__).parents[2] / "semaphore"
RUN_ID = secrets.token_hex(4)
NETWORK = f"semaphore-test-{RUN_ID}"
PASSWORD = secrets.token_hex(12)
# How the Supervisor names the app on its internal network.
APP_HOST = "94ee2189-semaphore.local.hass.io"

TARGET_SETUP = r"""
set -eu
apk add --no-cache openssh-server >/dev/null
ssh-keygen -q -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key
adduser -D -s /bin/sh deploy
echo "deploy:$(head -c 32 /dev/urandom | base64)" | chpasswd 2>/dev/null
ssh-keygen -q -t ed25519 -N '' -C test -f /root/client
install -d -o deploy -m 700 /home/deploy/.ssh
install -o deploy -m 600 /root/client.pub /home/deploy/.ssh/authorized_keys
mkdir /tmp/repo && cd /tmp/repo
cat > site.yml
git init -q -b main .
git add site.yml
git -c user.name=test -c user.email=test@example.com commit -q -m test
git clone -q --bare . /home/deploy/repo.git
chown -R deploy /home/deploy/repo.git
mkdir -p /run/sshd
touch /ready
exec /usr/sbin/sshd -D -e
"""

PLAYBOOK = """
- hosts: all
  gather_facts: false
  tasks:
    - ansible.builtin.assert:
        that: ansible_version.full == "%s"
    - ansible.builtin.ping:
"""


def run(*args, check=True, **kwargs):
    result = subprocess.run(
        [DOCKER, *args], capture_output=True, text=True, check=False, **kwargs
    )
    if check and result.returncode != 0:
        raise AssertionError(f"{args} failed:\n{result.stdout}{result.stderr}")
    return result


def wait_for(condition, what, timeout=120):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if result := condition():
            return result
        time.sleep(1)
    raise AssertionError(f"Timed out waiting for {what}")


def pinned_ansible():
    return re.search(r"^ansible-core==(\S+)", (APP_DIR / "requirements.in").read_text(), re.M)[1]


class App:
    """A container started the way the Supervisor does it."""

    def __init__(self, volume, options, *args, publish=True):
        self.name = f"semaphore-test-{secrets.token_hex(4)}"
        run(
            "run", "--rm", "-i", "--user", "0", "--entrypoint", "sh",
            "-v", f"{volume}:/data", IMAGE,
            "-c", "umask 077; cat > /data/options.json",
            input=json.dumps(options),
        )
        security = ["--security-opt", "seccomp=unconfined"]
        if APPARMOR_PROFILE:
            security += ["--security-opt", f"apparmor={APPARMOR_PROFILE}"]
        if publish:
            args = ("-p", "127.0.0.1::3000", *args)
        run(
            "run", "-d", "--name", self.name, "--network", NETWORK,
            "--network-alias", APP_HOST, *security,
            "-e", "TZ=Europe/Amsterdam", "-e", "SUPERVISOR_TOKEN=must-not-leak",
            "-v", f"{volume}:/data", *args, IMAGE,
        )
        self.cookie = ""
        self.base = None
        if publish:
            self.base = "http://" + run("port", self.name, "3000/tcp").stdout.split()[0]

    def logs(self):
        result = run("logs", self.name, check=False)
        return result.stdout + result.stderr

    def running(self):
        return run("inspect", "-f", "{{.State.Running}}", self.name).stdout.strip() == "true"

    def wait_ready(self):
        def ready():
            if not self.running():
                raise AssertionError(f"The app stopped:\n{self.logs()}")
            try:
                return self.request("GET", "/api/ping", raw=True) == b"pong"
            except OSError:
                return False

        wait_for(ready, "the app to start")
        return self

    def wait_exit(self):
        wait_for(lambda: not self.running(), "the app to exit")
        code = int(run("inspect", "-f", "{{.State.ExitCode}}", self.name).stdout)
        return code, self.logs()

    def exec(self, *command, user="1001:1001", check=True):
        return run("exec", "--user", user, self.name, *command, check=check)

    def request(self, method, path, body=None, raw=False):
        request = urllib.request.Request(
            self.base + path, method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Cookie": self.cookie},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                if cookie := response.headers.get("Set-Cookie"):
                    self.cookie = cookie.split(";")[0]
                content = response.read()
        except urllib.error.HTTPError as err:
            raise AssertionError(f"{method} {path}: {err.code} {err.read()}") from err
        return content if raw else json.loads(content or b"null")

    def login(self):
        self.request("POST", "/api/auth/login", {"auth": "admin", "password": PASSWORD})

    def run_task(self, template, expect):
        """Run a task until it is done and its output contains a text."""
        task = self.request("POST", "/api/project/1/tasks", {"template_id": template})
        path = f"/api/project/1/tasks/{task['id']}"
        done = ("success", "error", "stopped")
        status = wait_for(
            lambda: (s := self.request("GET", path)["status"]) in done and s, "the task"
        )

        def output():
            return "\n".join(line["output"] for line in self.request("GET", f"{path}/output"))

        # Semaphore can still be saving output after the status changed.
        try:
            wait_for(lambda: expect in output(), f"{expect!r} in the output", timeout=20)
        except AssertionError as err:
            raise AssertionError(f"{err}. Status {status}, output:\n{output()}") from None
        return status, output()

    def remove(self):
        run("rm", "-f", self.name, check=False)


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(run, "network", "rm", "-f", NETWORK, check=False)
        run("network", "create", NETWORK)
        cls.target = f"semaphore-test-target-{RUN_ID}"
        cls.addClassCleanup(run, "rm", "-f", cls.target, check=False)
        target = subprocess.Popen(
            [DOCKER, "run", "-i", "--name", cls.target, "--network", NETWORK,
             "--network-alias", "target", "--network-alias", "unknown",
             "--user", "0", "--entrypoint", "sh", IMAGE, "-c", TARGET_SETUP],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            text=True,
        )
        cls.addClassCleanup(target.wait)
        cls.addClassCleanup(target.kill)
        target.stdin.write(PLAYBOOK % pinned_ansible())
        target.stdin.close()
        wait_for(
            lambda: run("exec", cls.target, "test", "-e", "/ready", check=False).returncode == 0,
            "the SSH server",
        )
        read = lambda path: run("exec", cls.target, "cat", path).stdout.strip()
        cls.client_key = read("/root/client") + "\n"
        cls.host_key = " ".join(read("/etc/ssh/ssh_host_ed25519_key.pub").split()[:2])
        cls.other_key = " ".join(read("/root/client.pub").split()[:2])

    def volume(self):
        name = f"semaphore-test-{secrets.token_hex(4)}"
        run("volume", "create", name)
        self.addCleanup(run, "volume", "rm", "-f", name, check=False)
        return name

    def app(self, volume, *args, publish=True, **options):
        options = {
            "admin_username": "admin", "admin_email": "admin@example.com",
            "ssh_known_hosts": [], **options,
        }
        app = App(volume, options, *args, publish=publish)
        self.addCleanup(app.remove)
        return app

    def create_project(self, app):
        """Create a project with a template for a known and for an unknown host."""
        app.login()
        post = lambda path, **body: app.request(
            "POST", f"/api/project/1/{path}", {"project_id": 1, **body})
        app.request("POST", "/api/projects", {"name": "test"})
        key = post("keys", name="ssh", type="ssh",
                   ssh={"login": "deploy", "private_key": self.client_key})["id"]
        repo = post("repositories", name="repo", git_url="deploy@target:repo.git",
                    git_branch="main", ssh_key_id=key)["id"]
        env = post("environment", name="empty", json="{}", env="{}")["id"]
        templates = []
        for host in ("target", "unknown"):
            inventory = post("inventory", name=host, type="static", ssh_key_id=key,
                             inventory=f"{host} ansible_python_interpreter=/usr/bin/python3")["id"]
            templates.append(post(
                "templates", name=host, app="ansible", playbook="site.yml", type="",
                inventory_id=inventory, repository_id=repo, environment_id=env)["id"])
        return templates

    def test_host_keys_and_restore(self):
        volume = self.volume()
        trusted = [f"target {self.host_key}"]
        app = self.app(volume, admin_password=PASSWORD, ssh_known_hosts=trusted).wait_ready()
        known, unknown = self.create_project(app)

        with self.subTest("trusted host works for git and Ansible"):
            status, output = app.run_task(known, "PLAY RECAP")
            self.assertEqual(status, "success", output)

        with self.subTest("Ansible refuses an unknown host"):
            status, output = app.run_task(unknown, "Host key verification failed")
            self.assertEqual(status, "error", output)
            self.assertIn("TASK [", output)
        app.remove()

        # The strict ssh_config.d/semaphore.conf already refuses unknown hosts.
        # Put back the one of the official image, to test the Ansible settings.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.chmod(folder.name, 0o755)
        lax = Path(folder.name, "semaphore.conf")
        lax.write_text("Host *\n  StrictHostKeyChecking no\n  UserKnownHostsFile /dev/null\n")
        with self.subTest("Ansible refuses an unknown host without help of ssh_config"):
            app = self.app(
                volume, "-v", f"{lax}:/etc/ssh/ssh_config.d/semaphore.conf:ro",
                ssh_known_hosts=trusted,
            ).wait_ready()
            app.login()
            status, output = app.run_task(unknown, "Host key verification failed")
            self.assertEqual(status, "error", output)
            self.assertIn("TASK [", output)
            app.remove()

        with self.subTest("git refuses a changed host key"):
            app = self.app(volume, ssh_known_hosts=[f"target {self.other_key}"]).wait_ready()
            app.login()
            status, output = app.run_task(known, "Host key verification failed")
            self.assertEqual(status, "error", output)
            self.assertNotIn("TASK [", output)
            app.remove()

        with self.subTest("a copy of /data is a full backup"):
            copy = self.volume()
            run("run", "--rm", "--user", "0", "--entrypoint", "sh",
                "-v", f"{volume}:/old:ro", "-v", f"{copy}:/new", IMAGE, "-c", "cp -a /old/. /new/")
            app = self.app(copy, ssh_known_hosts=trusted).wait_ready()
            app.login()
            status, output = app.run_task(known, "PLAY RECAP")
            self.assertEqual(status, "success", output)
            app.remove()

        with self.subTest("refuses to start without the encryption keys"):
            run("run", "--rm", "--user", "0", "--entrypoint", "rm",
                "-v", f"{volume}:/data", IMAGE, "/data/keys.json")
            code, logs = self.app(volume, publish=False).wait_exit()
            self.assertNotEqual(code, 0)
            self.assertIn("keys.json is missing", logs)

    def test_least_privilege(self):
        # Stand-in for the API socket the Supervisor mounts into every app.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.chmod(folder.name, 0o755)
        server = socket.socket(socket.AF_UNIX)
        self.addCleanup(server.close)
        server.bind(f"{folder.name}/supervisor.sock")
        os.chmod(f"{folder.name}/supervisor.sock", 0o666)
        server.listen()

        app = self.app(
            self.volume(), "-v", f"{folder.name}:/run/supervisor/api:ro",
            admin_password=PASSWORD, ssh_known_hosts=[f"target {self.host_key}"],
        ).wait_ready()

        # Find the server: the process called "semaphore".
        pid = app.exec("sh", "-c", "grep -lx semaphore /proc/[0-9]*/comm").stdout.split("/")[2]
        status = app.exec("cat", f"/proc/{pid}/status").stdout
        self.assertRegex(status, r"Uid:\t1001\t1001\t1001\t1001")
        self.assertRegex(status, r"Gid:\t1001\t1001\t1001\t1001")
        self.assertRegex(status, r"Groups:\s*\n")
        self.assertRegex(status, r"CapEff:\t0{16}\n")
        self.assertRegex(status, r"NoNewPrivs:\t1")

        environ = app.exec("cat", f"/proc/{pid}/environ").stdout
        self.assertNotIn("SUPERVISOR", environ)
        self.assertIn("TZ=Europe/Amsterdam", environ)

        mode = app.exec("stat", "-c", "%u %a", "/etc/ssh/ssh_known_hosts").stdout.strip()
        self.assertEqual(mode, "0 644")
        for path in ("/data/keys.json", "/data/options.json", "/proc/1/environ"):
            self.assertNotEqual(app.exec("cat", path, check=False).returncode, 0, path)
        for path in ("/etc/ssh/ssh_known_hosts", "/run/semaphore/config.json"):
            result = app.exec("sh", "-c", f"echo >> {path}", check=False)
            self.assertNotEqual(result.returncode, 0, path)

        # The real socket is only for root. This one is open to everyone, to test
        # that the app itself keeps its tasks away from it.
        connect = ("import socket;"
                   "socket.socket(socket.AF_UNIX).connect('/run/supervisor/api/supervisor.sock')")
        result = app.exec("python3", "-c", connect, check=False)
        self.assertIn("PermissionError", result.stderr)
        app.exec("python3", "-c", connect, user="0")  # The socket itself works.

        if APPARMOR_PROFILE:
            label = app.exec("cat", f"/proc/{pid}/attr/current").stdout
            self.assertIn(f"{APPARMOR_PROFILE} (enforce)", label)
            result = app.exec("touch", "/usr/blocked-by-apparmor", user="0", check=False)
            self.assertIn("Permission denied", result.stderr)

    def test_tools(self):
        app = self.app(self.volume(), admin_password=PASSWORD).wait_ready()
        version = app.exec("ansible", "--version").stdout
        self.assertIn(f"[core {pinned_ansible()}]", version)
        # sops encrypts for an SSH key with its built-in age support.
        app.exec("sh", "-euc", """
            cd "$(mktemp -d)"
            ssh-keygen -q -t ed25519 -N '' -f key
            echo 'secret: value' > plain.yaml
            sops encrypt --age "$(cat key.pub)" plain.yaml > encrypted.yaml
            ! grep value encrypted.yaml
            SOPS_AGE_SSH_PRIVATE_KEY_FILE=key sops decrypt encrypted.yaml | grep -x 'secret: value'
        """)

    def test_health_and_stop(self):
        app = self.app(self.volume(), admin_password=PASSWORD).wait_ready()
        check = json.loads(run("inspect", "-f", "{{json .Config.Healthcheck.Test}}", app.name).stdout)
        self.assertEqual(check[0], "CMD")
        app.exec(*check[1:], user="0")
        # The Supervisor sees any other exit code as a crash.
        run("stop", app.name)
        self.assertEqual(app.wait_exit()[0], 0)

    def test_rejects_bad_options(self):
        cases = {
            "Set admin_password": {},
            "entry 2 is not a valid known_hosts line": {
                "ssh_known_hosts": [f"target {self.host_key}", "target ssh-ed25519 broken"]},
            "public_url must look like": {"public_url": "https://example.com/semaphore"},
        }
        for message, options in cases.items():
            with self.subTest(message):
                code, logs = self.app(self.volume(), publish=False, **options).wait_exit()
                self.assertNotEqual(code, 0)
                self.assertIn(message, logs)

    def test_nginx_without_host_port(self):
        """The server block from DOCS.md works, WebSocket included."""
        block = re.search(r"```nginx\n(.*?)```", (APP_DIR / "DOCS.md").read_text(), re.S)[1]
        self.assertIn(APP_HOST, block)
        app = self.app(
            self.volume(), publish=False,
            admin_password=PASSWORD, public_url="https://semaphore.example.com",
        )
        ports = run("inspect", "-f", "{{json .HostConfig.PortBindings}}", app.name).stdout.strip()
        self.assertIn(ports, ("{}", "null"))

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.chmod(folder.name, 0o755)
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=semaphore.example.com",
             "-keyout", f"{folder.name}/privkey.pem", "-out", f"{folder.name}/fullchain.pem"],
            check=True, capture_output=True,
        )
        os.chmod(f"{folder.name}/privkey.pem", 0o644)
        if "podman" in DOCKER:  # Podman has its DNS server on another address.
            resolv = app.exec("cat", "/etc/resolv.conf").stdout
            block = block.replace("127.0.0.11", re.search(r"nameserver (\S+)", resolv)[1])
        # The NGINX app of Home Assistant defines this map outside the server block.
        upgrade = ("map $http_upgrade $connection_upgrade "
                   "{ default upgrade; '' close; }\n")
        Path(folder.name, "default.conf").write_text(upgrade + block)

        nginx = f"semaphore-test-nginx-{RUN_ID}"
        self.addCleanup(run, "rm", "-f", nginx, check=False)
        run("run", "-d", "--name", nginx, "--network", NETWORK, "-p", "127.0.0.1::443",
            "-v", f"{folder.name}:/ssl:ro",
            "-v", f"{folder.name}/default.conf:/etc/nginx/conf.d/default.conf:ro", NGINX)
        host, port = run("port", nginx, "443/tcp").stdout.split()[0].rsplit(":", 1)
        context = ssl.create_default_context(cafile=f"{folder.name}/fullchain.pem")

        def request(head, body=""):
            with (
                socket.create_connection((host, int(port)), timeout=10) as raw,
                context.wrap_socket(raw, server_hostname="semaphore.example.com") as conn,
            ):
                conn.sendall(f"{head}\r\nHost: semaphore.example.com\r\n"
                             f"Content-Length: {len(body)}\r\n\r\n{body}".encode())
                return conn.recv(4096).decode(errors="replace")

        def ready():
            try:
                return " 200 " in request("GET /api/ping HTTP/1.1")
            except OSError:
                return False

        wait_for(ready, "NGINX to reach the app")
        login = request(
            "POST /api/auth/login HTTP/1.1\r\nContent-Type: application/json\r\n"
            "Origin: https://semaphore.example.com",
            json.dumps({"auth": "admin", "password": PASSWORD}),
        )
        self.assertIn(" 204 ", login.splitlines()[0])
        cookie = re.search(r"Set-Cookie: (semaphore=[^;]+)(.*)", login)
        self.assertIn("Secure", cookie[2])
        upgrade = request(
            f"GET /api/ws HTTP/1.1\r\nCookie: {cookie[1]}\r\nUpgrade: websocket\r\n"
            "Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
            "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ=="
        )
        self.assertIn(" 101 ", upgrade.splitlines()[0])


if __name__ == "__main__":
    unittest.main()
