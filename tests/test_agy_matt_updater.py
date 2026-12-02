"""
tests/test_agy_matt_updater.py

Public-seam behavioral and integration tests for Ticket 01:
Atomic Per-Project Self-Update Engine (`scripts/agy_matt/updater.py`) and
`agy-matt update` CLI integration:
- [UPD-01] 4-tier GitHub download cascade, 11-asset staging, cache purge, +x perms, atomic swap
- [UPD-02] --dry-run (--json and text) validates in temp staging with zero target mutation
- [UPD-03] Automatic migration of legacy symlinks (valid, ../.., dangling) to physical 11-asset bundle
- [ERR-UPD-01] Download/timeout failures, bad repo/branch/URL, traversal/escaping tarballs, bad manifest, missing assets
- [ERR-UPD-02] Git submodule fail-safe rejection, unwritable plugins dir, mid-flight OSError rollback
- [ERR-UPD-03] Authoring-root self-overwrite guard, double-nesting normalization, global plugin root rejection
- [EDGE-UPD-01] Nested cwd self-update idempotency with colliding stale backup directories
"""

from __future__ import annotations

import contextlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from typing import IO
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import urllib.response

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

REPO_ROOT = Path(__file__).resolve().parent.parent
AGY_MATT_BIN = REPO_ROOT / "scripts" / "agy-matt"
ENABLE_SCRIPT = REPO_ROOT / "scripts" / "enable-in-project.sh"

CANONICAL_ASSETS: tuple[str, ...] = (
    "plugin.json",
    "hooks.json",
    "icon.png",
    "README.md",
    "skills",
    "agents",
    "rules",
    "scripts",
    "templates",
)


def _create_9_asset_tree(
    root: Path,
    *,
    version: str = "1.2.3",
    plugin_name: str = "agy-matt",
    omit_assets: set[str] | None = None,
    include_authoring_clutter: bool = False,
    extra_10th_asset: bool = False,
    non_executable_scripts: bool = False,
    include_legacy_hooks_schemas: bool = False,
) -> Path:
    """Populate a realistic plugin source tree with 9 canonical runtime assets."""
    omitted = omit_assets or set()
    root.mkdir(parents=True, exist_ok=True)

    if "plugin.json" not in omitted:
        (root / "plugin.json").write_text(
            json.dumps({"name": plugin_name, "version": version}, indent=2) + "\n",
            encoding="utf-8",
        )
    if "hooks.json" not in omitted:
        (root / "hooks.json").write_text('{"hooks": {}}\n', encoding="utf-8")
    if "icon.png" not in omitted:
        (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\nfake-icon")
    if "README.md" not in omitted:
        (root / "README.md").write_text(f"# agy-matt {version}\n", encoding="utf-8")

    if "skills" not in omitted:
        (root / "skills" / "tdd").mkdir(parents=True, exist_ok=True)
        (root / "skills" / "tdd" / "SKILL.md").write_text("---\nname: tdd\ndescription: TDD\n---\n", encoding="utf-8")
    if "agents" not in omitted:
        (root / "agents").mkdir(parents=True, exist_ok=True)
        (root / "agents" / "spec-implementer.md").write_text("# Spec Implementer\n", encoding="utf-8")
    if "rules" not in omitted:
        (root / "rules").mkdir(parents=True, exist_ok=True)
        (root / "rules" / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
    if "scripts" not in omitted:
        pkg_dir = root / "scripts" / "agy_matt"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        for py_file in (REPO_ROOT / "scripts" / "agy_matt").glob("*.py"):
            shutil.copy2(py_file, pkg_dir / py_file.name)
        cli_dest = root / "scripts" / "agy-matt"
        shutil.copy2(REPO_ROOT / "scripts" / "agy-matt", cli_dest)
        gate_dest = root / "scripts" / "adaptive-gate.sh"
        gate_dest.write_text("#!/usr/bin/env bash\necho '{}'\n", encoding="utf-8")
        mode = 0o644 if non_executable_scripts else 0o755
        os.chmod(cli_dest, mode)
        os.chmod(gate_dest, mode)
    if "templates" not in omitted:
        (root / "templates").mkdir(parents=True, exist_ok=True)
        (root / "templates" / "CONSTRAINTS.md").write_text("# Constraints\n", encoding="utf-8")

    if include_legacy_hooks_schemas:
        (root / "hooks").mkdir(parents=True, exist_ok=True)
        hook_file = root / "hooks" / "research-cache.sh"
        hook_file.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        os.chmod(hook_file, 0o644 if non_executable_scripts else 0o755)
        (root / "schemas").mkdir(parents=True, exist_ok=True)
        (root / "schemas" / "workflow-schema.json").write_text("{}\n", encoding="utf-8")

    if include_authoring_clutter:
        for d in (".git", "tests", "evals", "docs", ".scratch", ".agents"):
            (root / d).mkdir(parents=True, exist_ok=True)
            (root / d / "marker.txt").write_text("authoring-only\n", encoding="utf-8")
        for f in ("PROJECT_STATE.md", "ARCHITECTURE.md", "CODING_STANDARDS.md", "GLOSSARY.md"):
            (root / f).write_text("authoring-doc\n", encoding="utf-8")
        cache_dir = root / "scripts" / "agy_matt" / "__pycache__"
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / "cli.cpython-314.pyc").write_bytes(b"\x00\x00pyc")
        (root / "skills" / ".DS_Store").write_bytes(b"ds")
        (root / "rules" / "Thumbs.db").write_bytes(b"thumbs")
        (root / "templates" / ".CONSTRAINTS.md.swp").write_bytes(b"swp")

    if extra_10th_asset:
        (root / "EXTRA_METADATA.json").write_text('{"extra": true}\n', encoding="utf-8")

    return root


def _build_tar_gz_bytes(source_dir: Path, *, top_prefix: str = "") -> bytes:
    """Create a gzipped tar archive from source_dir with optional top-level folder wrapper."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for item in sorted(source_dir.rglob("*")):
            rel = item.relative_to(source_dir)
            arcname = f"{top_prefix}/{rel.as_posix()}" if top_prefix else rel.as_posix()
            tf.add(item, arcname=arcname, recursive=False)
    return buf.getvalue()


RoutePayload = bytes | int | tuple[int, str]

_VIRTUAL_PORT_LOCK = threading.Lock()
_VIRTUAL_PORT_COUNTER = 18080
_LOOPBACK_HTTP_CACHE: bool | None = None


def _next_virtual_port() -> int:
    global _VIRTUAL_PORT_COUNTER
    with _VIRTUAL_PORT_LOCK:
        port = _VIRTUAL_PORT_COUNTER
        _VIRTUAL_PORT_COUNTER += 1
        return port


def _probe_loopback_http() -> bool:
    """Probe loopback 127.0.0.1 bind/listen/connect plus urllib HTTP roundtrip once."""
    global _LOOPBACK_HTTP_CACHE
    if os.environ.get("AGY_TEST_FORCE_SANDBOX_TRANSPORT") == "1":
        return False
    if _LOOPBACK_HTTP_CACHE is not None:
        return _LOOPBACK_HTTP_CACHE

    available = False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv_sock:
            srv_sock.bind(("127.0.0.1", 0))
            srv_sock.listen(1)
            sock_port = int(srv_sock.getsockname()[1])
            with socket.create_connection(("127.0.0.1", sock_port), timeout=1.0) as cli_sock:
                conn, _ = srv_sock.accept()
                conn.close()
                _ = cli_sock

        class _ProbeHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"OK")

            def log_message(self, format: str, *args: object) -> None:
                return

        probe_srv = ThreadingHTTPServer(("127.0.0.1", 0), _ProbeHandler)
        probe_thread = threading.Thread(target=probe_srv.serve_forever, daemon=True)
        probe_thread.start()
        try:
            probe_port = int(probe_srv.server_address[1])
            opener = urllib.request.build_opener()
            with opener.open(f"http://127.0.0.1:{probe_port}/__probe__", timeout=1.5) as resp:
                available = resp.read() == b"OK"
        finally:
            probe_srv.shutdown()
            probe_srv.server_close()
            probe_thread.join(timeout=2)
    except urllib.error.HTTPError as exc:
        exc.close()
        available = False
    except (OSError, urllib.error.URLError, http.client.HTTPException, TimeoutError):
        available = False

    _LOOPBACK_HTTP_CACHE = available
    return available


class _FixtureHTTPResponse(urllib.response.addinfourl):
    """Typed addinfourl subclass exposing .msg required by HTTPErrorProcessor."""

    def __init__(
        self,
        fp: IO[bytes],
        headers: http.client.HTTPMessage,
        url: str,
        *,
        code: int = 200,
        msg: str = "OK",
    ) -> None:
        super().__init__(fp, headers, url, code=code)
        self.msg = msg


class _FixtureRouteHandler(urllib.request.BaseHandler):
    """In-process urllib handler serving registered http://127.0.0.1:<port> routes."""

    # Runs ahead of ProxyHandler (100) so sandbox HTTP_PROXY cannot hijack registered fixtures.
    handler_order = 50

    def __init__(
        self,
        *,
        port: int,
        routes: dict[str, RoutePayload],
        requests_log: list[str],
        delay_seconds: float = 0.0,
        request_log_path: Path | None = None,
    ) -> None:
        self._port = port
        self._routes = routes
        self._requests = requests_log
        self._delay_seconds = delay_seconds
        self._request_log_path = request_log_path

    def http_open(
        self, req: urllib.request.Request
    ) -> urllib.response.addinfourl | http.client.HTTPResponse | None:
        parsed = urllib.parse.urlparse(req.full_url)
        try:
            req_port = parsed.port
        except ValueError:
            return None
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or req_port != self._port:
            return None

        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        self._requests.append(path)
        if self._request_log_path is not None:
            with self._request_log_path.open("a", encoding="utf-8") as lf:
                lf.write(f"{path}\n")

        if self._delay_seconds > 0:
            req_timeout: object = getattr(req, "timeout", None)
            if isinstance(req_timeout, (int, float)) and self._delay_seconds > float(req_timeout):
                raise socket.timeout("timed out")
            time.sleep(self._delay_seconds)

        payload = self._routes.get(path, 404)
        if isinstance(payload, bytes):
            headers = http.client.HTTPMessage()
            headers["Content-Type"] = "application/gzip"
            headers["Content-Length"] = str(len(payload))
            return _FixtureHTTPResponse(
                io.BytesIO(payload),
                headers,
                req.full_url,
                code=200,
                msg="OK",
            )

        if isinstance(payload, tuple):
            code, location = payload
            headers = http.client.HTTPMessage()
            headers["Location"] = location
            fp = _FixtureHTTPResponse(
                io.BytesIO(b""),
                headers,
                req.full_url,
                code=code,
                msg="Redirect",
            )
            try:
                redirected = self.parent.error("http", req, fp, code, "Redirect", headers)
            except Exception as exc:
                if not isinstance(exc, urllib.error.HTTPError):
                    fp.close()
                raise
            if isinstance(redirected, (urllib.response.addinfourl, http.client.HTTPResponse)):
                return redirected
            return None

        raise urllib.error.HTTPError(
            req.full_url,
            payload,
            f"HTTP {payload}",
            http.client.HTTPMessage(),
            io.BytesIO(b""),
        )


_SUBPROCESS_SITECUSTOMIZE_SOURCE = """\
from __future__ import annotations

import http.client
import io
import json
import os
from pathlib import Path
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.response


class _FixtureResp(urllib.response.addinfourl):
    def __init__(self, fp, headers, url, code=200, msg="OK"):
        super().__init__(fp, headers, url, code=code)
        self.msg = msg


def _install_fixture_transport() -> None:
    manifest_raw = os.environ.get("AGY_TEST_FIXTURE_MANIFEST")
    if not manifest_raw:
        return
    manifest_path = Path(manifest_raw)
    if not manifest_path.is_file():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    target_port = int(manifest["port"])
    delay_seconds = float(manifest.get("delay_seconds", 0.0))
    req_log = Path(manifest["request_log"])
    routes = manifest["routes"]
    real_build_opener = urllib.request.build_opener

    class _SubprocessFixtureHandler(urllib.request.BaseHandler):
        handler_order = 50

        def http_open(self, req):
            parsed = urllib.parse.urlparse(req.full_url)
            try:
                req_port = parsed.port
            except ValueError:
                return None
            if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or req_port != target_port:
                return None
            path = parsed.path or "/"
            if parsed.query:
                path = f"{path}?{parsed.query}"
            with req_log.open("a", encoding="utf-8") as lf:
                lf.write(f"{path}\\n")
            if delay_seconds > 0:
                req_timeout = getattr(req, "timeout", None)
                if isinstance(req_timeout, (int, float)) and delay_seconds > float(req_timeout):
                    raise socket.timeout("timed out")
                time.sleep(delay_seconds)
            entry = routes.get(path)
            if entry is None:
                raise urllib.error.HTTPError(
                    req.full_url, 404, "HTTP 404", http.client.HTTPMessage(), io.BytesIO(b"")
                )
            kind = entry["kind"]
            if kind == "bytes":
                data = Path(entry["file"]).read_bytes()
                hdrs = http.client.HTTPMessage()
                hdrs["Content-Type"] = "application/gzip"
                hdrs["Content-Length"] = str(len(data))
                return _FixtureResp(io.BytesIO(data), hdrs, req.full_url, code=200, msg="OK")
            if kind == "redirect":
                code = int(entry["code"])
                hdrs = http.client.HTTPMessage()
                hdrs["Location"] = str(entry["location"])
                fp = _FixtureResp(io.BytesIO(b""), hdrs, req.full_url, code=code, msg="Redirect")
                try:
                    return self.parent.error("http", req, fp, code, "Redirect", hdrs)
                except Exception as exc:
                    if not isinstance(exc, urllib.error.HTTPError):
                        fp.close()
                    raise
            code = int(entry["code"])
            raise urllib.error.HTTPError(
                req.full_url, code, f"HTTP {code}", http.client.HTTPMessage(), io.BytesIO(b"")
            )

    def _patched_build_opener(*handlers):
        return real_build_opener(_SubprocessFixtureHandler(), *handlers)

    urllib.request.build_opener = _patched_build_opener


_install_fixture_transport()
"""


class _FixtureHTTPServer:
    """Dual-mode HTTP fixture transport supporting in-process mock, loopback HTTP, and sandbox sitecustomize."""

    def __init__(
        self,
        routes: dict[str, RoutePayload],
        *,
        delay_seconds: float = 0.0,
        in_process: bool = False,
    ) -> None:
        self.routes = routes
        self.delay_seconds = delay_seconds
        self._in_process = in_process
        self._requests: list[str] = []
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._exit_stack: contextlib.ExitStack | None = None
        self._temp_dir_obj: tempfile.TemporaryDirectory[str] | None = None
        self._temp_dir_path: Path | None = None
        self._manifest_path: Path | None = None
        self._request_log_path: Path | None = None
        self._port: int = 0
        self.transport_mode: str = "in-process"

        if in_process:
            self._port = _next_virtual_port()
            self.transport_mode = "in-process"
            return

        if _probe_loopback_http():
            self.transport_mode = "loopback"
            server_ref = self

            class Handler(BaseHTTPRequestHandler):
                def do_GET(self) -> None:  # noqa: N802
                    server_ref._requests.append(self.path)
                    if server_ref.delay_seconds > 0:
                        time.sleep(server_ref.delay_seconds)
                    payload = server_ref.routes.get(self.path, 404)
                    if isinstance(payload, tuple):
                        code, location = payload
                        self.send_response(code)
                        self.send_header("Location", location)
                        self.end_headers()
                        return
                    if isinstance(payload, int):
                        self.send_response(payload)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/gzip")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    try:
                        self.wfile.write(payload)
                    except (BrokenPipeError, ConnectionResetError):
                        pass

                def log_message(self, format: str, *args: object) -> None:
                    return

            self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            self._port = int(self._httpd.server_address[1])
            self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        else:
            self.transport_mode = "sandbox-sitecustomize"
            self._port = _next_virtual_port()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    @property
    def transport_temp_dir(self) -> Path | None:
        return self._temp_dir_path

    @property
    def requests(self) -> list[str]:
        if self._request_log_path is not None and self._request_log_path.is_file():
            raw = self._request_log_path.read_text(encoding="utf-8")
            return [line for line in raw.splitlines() if line]
        return list(self._requests)

    def subprocess_env(self, base_env: dict[str, str] | None = None) -> dict[str, str] | None:
        if self.transport_mode != "sandbox-sitecustomize":
            return dict(base_env) if base_env is not None else None
        assert self._temp_dir_path is not None and self._manifest_path is not None
        self._write_manifest()
        env = dict(base_env) if base_env is not None else dict(os.environ)
        existing_pypath = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{self._temp_dir_path}:{existing_pypath}" if existing_pypath else str(self._temp_dir_path)
        )
        env["AGY_TEST_FIXTURE_MANIFEST"] = str(self._manifest_path)
        return env

    def _install_in_process_patch(self) -> None:
        real_build_opener = urllib.request.build_opener

        def _patched_build_opener(
            *handlers: urllib.request.BaseHandler | type[urllib.request.BaseHandler],
        ) -> urllib.request.OpenerDirector:
            # Fresh handler per opener so OpenerDirector.add_handler never overwrites another opener's .parent.
            route_handler = _FixtureRouteHandler(
                port=self._port,
                routes=self.routes,
                requests_log=self._requests,
                delay_seconds=self.delay_seconds,
                request_log_path=self._request_log_path,
            )
            return real_build_opener(route_handler, *handlers)

        self._exit_stack = contextlib.ExitStack()
        self._exit_stack.enter_context(
            mock.patch("urllib.request.build_opener", side_effect=_patched_build_opener)
        )

    def _write_manifest(self) -> None:
        assert (
            self._temp_dir_path is not None
            and self._manifest_path is not None
            and self._request_log_path is not None
        )
        payload_dir = self._temp_dir_path / "payloads"
        payload_dir.mkdir(exist_ok=True)
        serialized_routes: dict[str, dict[str, object]] = {}
        for idx, (route_path, payload) in enumerate(self.routes.items()):
            if isinstance(payload, bytes):
                blob_path = payload_dir / f"route_{idx}.bin"
                blob_path.write_bytes(payload)
                serialized_routes[route_path] = {"kind": "bytes", "file": str(blob_path)}
            elif isinstance(payload, tuple):
                code, location = payload
                serialized_routes[route_path] = {
                    "kind": "redirect",
                    "code": code,
                    "location": location,
                }
            else:
                serialized_routes[route_path] = {"kind": "status", "code": payload}

        self._manifest_path.write_text(
            json.dumps(
                {
                    "port": self._port,
                    "delay_seconds": self.delay_seconds,
                    "request_log": str(self._request_log_path),
                    "routes": serialized_routes,
                }
            ),
            encoding="utf-8",
        )

    def _setup_sandbox_sitecustomize(self) -> None:
        self._temp_dir_obj = tempfile.TemporaryDirectory(prefix="agy-matt-sandbox-transport-")
        temp_root = Path(self._temp_dir_obj.name)
        self._temp_dir_path = temp_root
        self._request_log_path = temp_root / "requests.log"
        self._request_log_path.write_text("", encoding="utf-8")
        self._manifest_path = temp_root / "manifest.json"
        self._write_manifest()
        (temp_root / "sitecustomize.py").write_text(
            _SUBPROCESS_SITECUSTOMIZE_SOURCE,
            encoding="utf-8",
        )

    def __enter__(self) -> _FixtureHTTPServer:
        if self.transport_mode == "loopback":
            assert self._thread is not None
            self._thread.start()
        elif self.transport_mode == "sandbox-sitecustomize":
            self._setup_sandbox_sitecustomize()
            self._install_in_process_patch()
        else:
            self._install_in_process_patch()
        return self

    def __exit__(self, *args: object) -> None:
        if self._exit_stack is not None:
            self._exit_stack.close()
            self._exit_stack = None
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        if self._temp_dir_obj is not None:
            # Preserve subprocess-recorded paths before deleting the temporary log file.
            self._requests = self.requests
            self._request_log_path = None
            self._temp_dir_obj.cleanup()
            self._temp_dir_obj = None


class TestAgyMattUpdater(unittest.TestCase):
    def test_upd_01_four_tier_cascade_clean_9_assets_perms_and_atomic_swap(self) -> None:
        """
        [UPD-01]: run_self_update() and CLI cascade through release, branch, gh-api, and
        git-clone strategies with bounded timeouts, stage strictly 9 runtime assets, strip
        authoring files & caches, enforce +x on scripts/, and clean up backups.
        """
        from scripts.agy_matt import CANONICAL_RUNTIME_ASSETS as PKG_CANONICAL_ASSETS
        from scripts.agy_matt.updater import (
            CANONICAL_RUNTIME_ASSETS,
            UpdateConfig,
            run_self_update,
        )

        self.assertEqual(CANONICAL_RUNTIME_ASSETS, CANONICAL_ASSETS)
        self.assertEqual(PKG_CANONICAL_ASSETS, CANONICAL_ASSETS)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src_tree = _create_9_asset_tree(
                tmp / "src-release",
                version="2.0.0",
                include_authoring_clutter=True,
                extra_10th_asset=True,
                non_executable_scripts=True,
            )
            release_tgz = _build_tar_gz_bytes(src_tree)
            branch_tgz = _build_tar_gz_bytes(src_tree, top_prefix="agy-matt-main")

            # Strategy 1: release tarball via CLI inside installed consumer workspace
            ws1 = tmp / "ws-release"
            plugin1 = ws1 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin1, version="1.0.0")
            (plugin1 / "STALE_OLD_FILE.txt").write_text("stale", encoding="utf-8")

            with _FixtureHTTPServer(
                {"/satriyabajuhitam/agy-matt/releases/latest/download/agy-matt.tar.gz": release_tgz}
            ) as srv:
                proc = subprocess.run(
                    [
                        str(plugin1 / "scripts" / "agy-matt"),
                        "update",
                        "--base-url",
                        srv.base_url,
                    ],
                    cwd=str(ws1),
                    env=srv.subprocess_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                self.assertEqual(
                    srv.requests,
                    ["/satriyabajuhitam/agy-matt/releases/latest/download/agy-matt.tar.gz"],
                )

            top_entries = {p.name for p in plugin1.iterdir()}
            self.assertEqual(top_entries, set(CANONICAL_ASSETS))
            self.assertFalse((plugin1 / "STALE_OLD_FILE.txt").exists())
            self.assertFalse((plugin1 / "EXTRA_METADATA.json").exists())
            self.assertFalse(list(plugin1.rglob("__pycache__")))
            self.assertFalse(list(plugin1.rglob("*.pyc")))
            self.assertFalse(list(plugin1.rglob(".DS_Store")))
            self.assertFalse(list(plugin1.rglob("Thumbs.db")))
            self.assertFalse(list(plugin1.rglob("*.swp")))
            manifest = json.loads((plugin1 / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["version"], "2.0.0")
            self.assertTrue(os.access(plugin1 / "scripts" / "agy-matt", os.X_OK))
            self.assertTrue(os.access(plugin1 / "scripts" / "adaptive-gate.sh", os.X_OK))
            self.assertFalse((plugin1 / "hooks").exists())
            self.assertFalse((plugin1 / "schemas").exists())
            self.assertEqual([p.name for p in (ws1 / ".agents" / "plugins").iterdir()], ["agy-matt"])

            # Strategy 2: branch archive fallback (release returns 404)
            ws2 = tmp / "ws-branch"
            plugin2 = ws2 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin2, version="1.0.0")
            with _FixtureHTTPServer(
                {
                    "/satriyabajuhitam/agy-matt/releases/latest/download/agy-matt.tar.gz": 404,
                    "/satriyabajuhitam/agy-matt/archive/refs/heads/main.tar.gz": branch_tgz,
                },
                in_process=True,
            ) as srv2:
                res2 = run_self_update(
                    UpdateConfig(root=ws2, base_url=srv2.base_url, connect_timeout=10, max_time=120)
                )
                self.assertEqual(res2.strategy, "branch")
                self.assertEqual(res2.asset_count, 9)
                self.assertEqual({p.name for p in plugin2.iterdir()}, set(CANONICAL_ASSETS))

            # Strategy 3: gh api fallback (release & branch 404, no explicit URL override)
            ws3 = tmp / "ws-gh"
            plugin3 = ws3 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin3, version="1.0.0")
            bin_dir3 = tmp / "bin-gh"
            bin_dir3.mkdir()
            gh_tar_path = tmp / "gh-tar.tar.gz"
            gh_tar_path.write_bytes(branch_tgz)
            gh_shim = bin_dir3 / "gh"
            gh_shim.write_text(
                f"#!/usr/bin/env bash\ncat {str(gh_tar_path)!r}\n",
                encoding="utf-8",
            )
            os.chmod(gh_shim, 0o755)
            with _FixtureHTTPServer({}, in_process=True) as srv3:
                old_path = os.environ.get("PATH", "")
                with mock.patch.dict(os.environ, {"PATH": f"{bin_dir3}:{old_path}"}):
                    res3 = run_self_update(UpdateConfig(root=ws3, base_url=srv3.base_url))
                    self.assertEqual(res3.strategy, "gh-api")
                    self.assertEqual({p.name for p in plugin3.iterdir()}, set(CANONICAL_ASSETS))

            # Strategy 4: git clone fallback (release & branch 404, gh fails)
            ws4 = tmp / "ws-git"
            plugin4 = ws4 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin4, version="1.0.0")
            bin_dir4 = tmp / "bin-git"
            bin_dir4.mkdir()
            gh_fail = bin_dir4 / "gh"
            gh_fail.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            os.chmod(gh_fail, 0o755)
            git_shim = bin_dir4 / "git"
            git_shim.write_text(
                f"#!/usr/bin/env python3\n"
                f"import shutil, sys\n"
                f"if len(sys.argv) >= 2 and sys.argv[1] == 'clone':\n"
                f"    shutil.copytree({str(src_tree)!r}, sys.argv[-1])\n"
                f"    sys.exit(0)\n"
                f"sys.exit(1)\n",
                encoding="utf-8",
            )
            os.chmod(git_shim, 0o755)
            with _FixtureHTTPServer({}, in_process=True) as srv4:
                old_path = os.environ.get("PATH", "")
                with mock.patch.dict(os.environ, {"PATH": f"{bin_dir4}:{old_path}"}):
                    res4 = run_self_update(UpdateConfig(root=ws4, base_url=srv4.base_url))
                    self.assertEqual(res4.strategy, "git-clone")
                    self.assertEqual({p.name for p in plugin4.iterdir()}, set(CANONICAL_ASSETS))

    def test_upd_02_dry_run_validates_in_staging_without_mutating_target(self) -> None:
        """
        [UPD-02]: --dry-run (with --json and default text output) stages and validates
        in temporary staging while leaving .agents/plugins/agy-matt byte-for-byte intact.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ws = tmp / "ws"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")
            sentinel = plugin / "SENTINEL.txt"
            sentinel.write_text("keep-me-unchanged\n", encoding="utf-8")
            manifest_before = (plugin / "plugin.json").read_bytes()

            new_tree = _create_9_asset_tree(
                tmp / "new-tree", version="3.0.0", include_authoring_clutter=True
            )
            release_tgz = _build_tar_gz_bytes(new_tree)

            with _FixtureHTTPServer({"/release.tar.gz": release_tgz}) as srv:
                proc_json = subprocess.run(
                    [
                        str(plugin / "scripts" / "agy-matt"),
                        "update",
                        "--release-url",
                        f"{srv.base_url}/release.tar.gz",
                        "--dry-run",
                        "--json",
                    ],
                    cwd=str(ws),
                    env=srv.subprocess_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_json.returncode, 0, msg=proc_json.stderr)
                payload = json.loads(proc_json.stdout)
                self.assertTrue(payload["dryRun"])
                self.assertEqual(payload["strategy"], "release")
                self.assertEqual(payload["assetCount"], 9)
                self.assertEqual(payload["version"], "3.0.0")

                proc_text = subprocess.run(
                    [
                        str(plugin / "scripts" / "agy-matt"),
                        "update",
                        "--release-url",
                        f"{srv.base_url}/release.tar.gz",
                        "--dry-run",
                    ],
                    cwd=str(ws),
                    env=srv.subprocess_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_text.returncode, 0, msg=proc_text.stderr)
                self.assertIn("release", proc_text.stdout)

            self.assertEqual((plugin / "plugin.json").read_bytes(), manifest_before)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep-me-unchanged\n")
            self.assertEqual([p.name for p in (ws / ".agents" / "plugins").iterdir()], ["agy-matt"])

    def test_upd_03_migrates_legacy_symlinks_without_mutating_symlink_target(self) -> None:
        """
        [UPD-03]: Legacy symbolic links (valid local checkout, ../.., and dangling) are
        automatically replaced with standalone physical 11-asset directories without mutating
        the symlink target, and enable-in-project.sh --verify exits 0.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            new_tree = _create_9_asset_tree(tmp / "new-release", version="2.1.0")
            release_tgz = _build_tar_gz_bytes(new_tree)

            external_checkout = _create_9_asset_tree(tmp / "external-checkout", version="0.9.0")
            marker = external_checkout / "DO_NOT_MUTATE.txt"
            marker.write_text("untouched\n", encoding="utf-8")

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                # Case 1: valid local symlink; Case 2: ../.. symlink; Case 3: dangling symlink
                cases: tuple[tuple[str, Path], ...] = (
                    ("valid-local", external_checkout),
                    ("dotdot", Path("../..")),
                    ("dangling", tmp / "nonexistent-target-dir"),
                )
                for case_name, link_target in cases:
                    with self.subTest(case=case_name):
                        ws = tmp / f"ws-{case_name}"
                        plugins_dir = ws / ".agents" / "plugins"
                        plugins_dir.mkdir(parents=True)
                        if case_name == "dotdot":
                            _create_9_asset_tree(ws, version="0.1.0")
                        plugin_link = plugins_dir / "agy-matt"
                        plugin_link.symlink_to(link_target)

                        proc = subprocess.run(
                            [
                                str(AGY_MATT_BIN),
                                "update",
                                "--root",
                                str(ws),
                                "--release-url",
                                f"{srv.base_url}/rel.tar.gz",
                            ],
                            cwd=str(ws),
                            env=srv.subprocess_env(),
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                        self.assertFalse(plugin_link.is_symlink())
                        self.assertTrue(plugin_link.is_dir())
                        self.assertEqual({p.name for p in plugin_link.iterdir()}, set(CANONICAL_ASSETS))
                        self.assertEqual(
                            json.loads((plugin_link / "plugin.json").read_text(encoding="utf-8"))["version"],
                            "2.1.0",
                        )

                        proc_verify = subprocess.run(
                            [str(ENABLE_SCRIPT), str(ws), "--verify"],
                            cwd=str(ws),
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(proc_verify.returncode, 0, msg=proc_verify.stderr)

            self.assertEqual(marker.read_text(encoding="utf-8"), "untouched\n")
            self.assertEqual(
                json.loads((external_checkout / "plugin.json").read_text(encoding="utf-8"))["version"],
                "0.9.0",
            )

    def test_err_upd_01_rejects_bad_inputs_timeouts_malicious_tarballs_and_incomplete_bundles(self) -> None:
        """
        [ERR-UPD-01] & [ERR-CLI-04]: Malformed inputs, disallowed URL schemes, non-existent --root,
        timeouts/download failures, traversal/escaping tarballs, invalid plugin.json, and missing
        runtime assets abort cleanly without mutating target or leaking staging dirs.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            UpdateValidationError,
            run_self_update,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ws = tmp / "ws"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")
            sentinel = plugin / "SENTINEL.txt"
            sentinel.write_text("intact\n", encoding="utf-8")

            # Validation errors -> exit 2
            bad_configs = [
                UpdateConfig(root=ws, repo="../evil"),
                UpdateConfig(root=ws, repo="owner/repo;rm"),
                UpdateConfig(root=ws, repo="invalid repo!"),
                UpdateConfig(root=ws, branch="../escape"),
                UpdateConfig(root=ws, branch="main;id"),
                UpdateConfig(root=ws, base_url="file:///etc/passwd"),
                UpdateConfig(root=ws, release_url="ftp://example.com/a.tar.gz"),
                UpdateConfig(root=ws, branch_url="javascript:alert(1)"),
            ]
            for cfg in bad_configs:
                with self.subTest(cfg=cfg):
                    with self.assertRaises(UpdateValidationError):
                        run_self_update(cfg)

            # Non-existent --root -> exit 1 (UpdateError)
            with self.assertRaises(UpdateError):
                run_self_update(UpdateConfig(root=tmp / "nonexistent-xyz"))

            # Timeout / failing download -> UpdateError
            with _FixtureHTTPServer(
                {"/slow.tar.gz": b"late"}, delay_seconds=1.5, in_process=True
            ) as slow_srv:
                with self.assertRaises(UpdateError):
                    run_self_update(
                        UpdateConfig(
                            root=ws,
                            release_url=f"{slow_srv.base_url}/slow.tar.gz",
                            branch_url=f"{slow_srv.base_url}/missing.tar.gz",
                            connect_timeout=1,
                            max_time=1,
                        )
                    )

            # Malicious tarballs (absolute path, .. traversal, escaping symlink, escaping hardlink)
            def _make_malicious_tar(kind: str) -> bytes:
                buf = io.BytesIO()
                with tarfile.open(fileobj=buf, mode="w:gz") as tf:
                    info = tarfile.TarInfo()
                    if kind == "abs":
                        info.name = "/etc/evil"
                        data = b"pwn"
                        info.size = len(data)
                        tf.addfile(info, io.BytesIO(data))
                    elif kind == "dotdot":
                        info.name = "../../outside.txt"
                        data = b"pwn"
                        info.size = len(data)
                        tf.addfile(info, io.BytesIO(data))
                    elif kind == "symlink":
                        info.name = "scripts/evil_link"
                        info.type = tarfile.SYMTYPE
                        info.linkname = "../../../../etc/passwd"
                        tf.addfile(info)
                    elif kind == "hardlink":
                        info.name = "scripts/evil_hard"
                        info.type = tarfile.LNKTYPE
                        info.linkname = "../../outside.txt"
                        tf.addfile(info)
                return buf.getvalue()

            for kind in ("abs", "dotdot", "symlink", "hardlink"):
                with self.subTest(malicious_tar=kind):
                    bad_tgz = _make_malicious_tar(kind)
                    with _FixtureHTTPServer({"/bad.tar.gz": bad_tgz}, in_process=True) as srv:
                        with self.assertRaises(UpdateError):
                            run_self_update(
                                UpdateConfig(root=ws, release_url=f"{srv.base_url}/bad.tar.gz")
                            )

            # Missing/wrong plugin.json -> UpdateValidationError (exit 2)
            bad_manifest_tree = _create_9_asset_tree(tmp / "wrong-name", plugin_name="evil-plugin")
            wrong_name_tgz = _build_tar_gz_bytes(bad_manifest_tree)
            no_manifest_tree = _create_9_asset_tree(tmp / "no-manifest", omit_assets={"plugin.json"})
            no_manifest_tgz = _build_tar_gz_bytes(no_manifest_tree)
            for tgz in (wrong_name_tgz, no_manifest_tgz):
                with _FixtureHTTPServer({"/m.tar.gz": tgz}, in_process=True) as srv:
                    with self.assertRaises(UpdateValidationError):
                        run_self_update(
                            UpdateConfig(root=ws, release_url=f"{srv.base_url}/m.tar.gz")
                        )

            # Missing runtime asset (templates) or broken symlink inside asset -> UpdateError (exit 1)
            incomplete_tree = _create_9_asset_tree(tmp / "no-templates", omit_assets={"templates"})
            incomplete_tgz = _build_tar_gz_bytes(incomplete_tree)
            with _FixtureHTTPServer({"/inc.tar.gz": incomplete_tgz}, in_process=True) as srv:
                with self.assertRaises(UpdateError):
                    run_self_update(
                        UpdateConfig(root=ws, release_url=f"{srv.base_url}/inc.tar.gz")
                    )

            from scripts.agy_matt.updater import validate_staged_bundle

            broken_asset_tree = _create_9_asset_tree(tmp / "broken-asset")
            (broken_asset_tree / "skills" / "broken_link").symlink_to("does-not-exist")
            with self.assertRaises(UpdateError):
                validate_staged_bundle(broken_asset_tree)

            self.assertEqual(sentinel.read_text(encoding="utf-8"), "intact\n")
            self.assertEqual([p.name for p in (ws / ".agents" / "plugins").iterdir()], ["agy-matt"])

    def test_err_upd_02_submodule_rejection_unwritable_dir_and_midflight_rollback(self) -> None:
        """
        [ERR-UPD-02]:
        (a) Git submodule (.git or .gitmodules) aborts BEFORE download with remediation cmd;
        (b) Unwritable .agents/plugins/ fails with exit 1 leaving existing bundle intact;
        (c) Mid-flight OSError during atomic rename restores .agy-matt.bak.<pid> cleanly.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            atomic_swap_bundle,
            run_self_update,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            new_tree = _create_9_asset_tree(tmp / "new-release", version="2.0.0")
            release_tgz = _build_tar_gz_bytes(new_tree)

            # (a1) .git present inside .agents/plugins/agy-matt
            ws_sub1 = tmp / "ws-sub1"
            sub1 = ws_sub1 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(sub1, version="1.0.0")
            (sub1 / ".git").write_text("gitdir: ../../.git/modules/agy-matt\n", encoding="utf-8")

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                proc_sub1 = subprocess.run(
                    [
                        str(AGY_MATT_BIN),
                        "update",
                        "--root",
                        str(ws_sub1),
                        "--release-url",
                        f"{srv.base_url}/rel.tar.gz",
                    ],
                    cwd=str(ws_sub1),
                    env=srv.subprocess_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_sub1.returncode, 1)
                self.assertIn("git submodule update --remote --merge .agents/plugins/agy-matt", proc_sub1.stderr)
                self.assertEqual(srv.requests, [], "Must abort BEFORE downloading!")

            # (a2) .gitmodules declares .agents/plugins/agy-matt
            ws_sub2 = tmp / "ws-sub2"
            sub2 = ws_sub2 / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(sub2, version="1.0.0")
            (ws_sub2 / ".gitmodules").write_text(
                '[submodule ".agents/plugins/agy-matt"]\n\tpath = .agents/plugins/agy-matt\n\turl = https://github.com/satriyabajuhitam/agy-matt.git\n',
                encoding="utf-8",
            )
            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv2:
                proc_sub2 = subprocess.run(
                    [
                        str(AGY_MATT_BIN),
                        "update",
                        "--root",
                        str(ws_sub2),
                        "--release-url",
                        f"{srv2.base_url}/rel.tar.gz",
                    ],
                    cwd=str(ws_sub2),
                    env=srv2.subprocess_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_sub2.returncode, 1)
                self.assertIn("git submodule update --remote --merge .agents/plugins/agy-matt", proc_sub2.stderr)
                self.assertEqual(srv2.requests, [], "Must abort BEFORE downloading!")

            # (b) Unwritable .agents/plugins/ (chmod 555)
            if os.geteuid() != 0:
                ws_ro = tmp / "ws-ro"
                plugins_ro = ws_ro / ".agents" / "plugins"
                plugin_ro = plugins_ro / "agy-matt"
                _create_9_asset_tree(plugin_ro, version="1.0.0")
                (plugin_ro / "KEEP.txt").write_text("safe\n", encoding="utf-8")
                os.chmod(plugins_ro, 0o555)
                try:
                    with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv3:
                        proc_ro = subprocess.run(
                            [
                                str(AGY_MATT_BIN),
                                "update",
                                "--root",
                                str(ws_ro),
                                "--release-url",
                                f"{srv3.base_url}/rel.tar.gz",
                            ],
                            cwd=str(ws_ro),
                            env=srv3.subprocess_env(),
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(proc_ro.returncode, 1)
                        self.assertIn("writable", proc_ro.stderr.lower())
                        self.assertEqual((plugin_ro / "KEEP.txt").read_text(encoding="utf-8"), "safe\n")
                finally:
                    os.chmod(plugins_ro, 0o755)

            # (c) Mid-flight OSError on atomic sibling swap restores backup automatically
            ws_fail = tmp / "ws-fail"
            plugin_fail = ws_fail / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin_fail, version="1.0.0")
            (plugin_fail / "ROLLBACK_SENTINEL.txt").write_text("original-bundle\n", encoding="utf-8")

            real_replace = os.replace
            call_count = 0

            def failing_second_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
                nonlocal call_count
                call_count += 1
                if call_count == 2:
                    raise OSError("Simulated mid-flight rename failure")
                real_replace(src, dst)

            with mock.patch("scripts.agy_matt.updater.os.replace", side_effect=failing_second_replace):
                with self.assertRaises(UpdateError):
                    atomic_swap_bundle(new_tree, plugin_fail)

            self.assertTrue(plugin_fail.is_dir())
            self.assertEqual(
                (plugin_fail / "ROLLBACK_SENTINEL.txt").read_text(encoding="utf-8"),
                "original-bundle\n",
            )
            self.assertEqual(
                json.loads((plugin_fail / "plugin.json").read_text(encoding="utf-8"))["version"],
                "1.0.0",
            )
            self.assertEqual([p.name for p in (ws_fail / ".agents" / "plugins").iterdir()], ["agy-matt"])

    def test_err_upd_03_authoring_guard_double_nesting_and_global_prohibition(self) -> None:
        """
        [ERR-UPD-03]: Authoring-root self-overwrite guard confines to <repo>/.agents/plugins/agy-matt,
        normalizes --root <ws>/.agents/plugins/agy-matt without double-nesting, and rejects
        ~/.gemini/config/plugins with exit 1 under Global Install Prohibition.
        """
        from scripts.agy_matt.updater import UpdateError, atomic_swap_bundle, resolve_plugin_target

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            new_tree = _create_9_asset_tree(tmp / "new-release", version="2.5.0")
            release_tgz = _build_tar_gz_bytes(new_tree)

            # (a) Invoked from authoring repo root
            authoring_repo = _create_9_asset_tree(
                tmp / "agy-matt-authoring",
                version="0.1.0",
                include_authoring_clutter=True,
            )
            (authoring_repo / "tests" / "sentinel_test.py").write_text("KEEP = True\n", encoding="utf-8")

            resolved_auth = resolve_plugin_target(cwd=authoring_repo)
            self.assertEqual(resolved_auth, (authoring_repo / ".agents" / "plugins" / "agy-matt").resolve())

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                proc_auth = subprocess.run(
                    [
                        str(authoring_repo / "scripts" / "agy-matt"),
                        "update",
                        "--release-url",
                        f"{srv.base_url}/rel.tar.gz",
                    ],
                    cwd=str(authoring_repo),
                    env=srv.subprocess_env(),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc_auth.returncode, 0, msg=proc_auth.stderr)

            # Authoring files intact; update went strictly to .agents/plugins/agy-matt
            self.assertEqual((authoring_repo / "tests" / "sentinel_test.py").read_text(encoding="utf-8"), "KEEP = True\n")
            self.assertEqual(
                json.loads((authoring_repo / "plugin.json").read_text(encoding="utf-8"))["version"],
                "0.1.0",
            )
            self.assertEqual(
                json.loads(
                    (authoring_repo / ".agents" / "plugins" / "agy-matt" / "plugin.json").read_text(
                        encoding="utf-8"
                    )
                )["version"],
                "2.5.0",
            )

            # Direct atomic_swap_bundle guard refuses authoring repo path
            with self.assertRaises(UpdateError):
                atomic_swap_bundle(new_tree, authoring_repo)

            # (b) --root <workspace>/.agents/plugins/agy-matt normalizes without double-nesting
            ws = tmp / "consumer"
            ws_plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(ws_plugin, version="1.0.0")
            normalized = resolve_plugin_target(ws_plugin)
            self.assertEqual(normalized, ws_plugin.resolve())
            self.assertFalse((ws_plugin / ".agents" / "plugins" / "agy-matt").exists())

            # (c) ~/.gemini/config/plugins rejected with exit 1
            fake_home = tmp / "home"
            fake_home.mkdir()
            for bad_global in (
                fake_home / ".gemini" / "config" / "plugins" / "agy-matt",
                fake_home / ".gemini" / "config" / "plugins",
            ):
                with self.subTest(bad_global=bad_global):
                    env_home = {**os.environ, "HOME": str(fake_home)}
                    proc_global = subprocess.run(
                        [str(AGY_MATT_BIN), "update", "--root", str(bad_global)],
                        cwd=str(tmp),
                        env=env_home,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_global.returncode, 1)
                    self.assertIn("Global Install Prohibition", proc_global.stderr)
                    self.assertFalse((fake_home / ".gemini").exists())

    def test_edge_upd_01_nested_cwd_sequential_self_update_with_colliding_backups(self) -> None:
        """
        [EDGE-UPD-01]: Two sequential self-updates from deeply nested subdirectory with
        colliding stale .agy-matt.bak.* directories succeed idempotently with zero import crashes
        and without deleting unrelated concurrent backups.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            project = tmp / "monorepo"
            nested_cwd = project / "packages" / "api" / "src"
            nested_cwd.mkdir(parents=True)
            plugin = project / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")

            stale_bak_1 = project / ".agents" / "plugins" / ".agy-matt.bak.99999"
            stale_bak_1.mkdir()
            (stale_bak_1 / "keep.txt").write_text("stale-99999\n", encoding="utf-8")

            # Also seed colliding .agy-matt.bak.<pid> for child process simulation via API call
            from scripts.agy_matt.updater import UpdateConfig, run_self_update

            colliding_pid_bak = project / ".agents" / "plugins" / f".agy-matt.bak.{os.getpid()}"
            colliding_pid_bak.mkdir()
            (colliding_pid_bak / "concurrent.txt").write_text("concurrent\n", encoding="utf-8")

            new_tree = _create_9_asset_tree(tmp / "v3", version="3.1.4")
            release_tgz = _build_tar_gz_bytes(new_tree)

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}, in_process=True) as inproc_srv:
                res_api = run_self_update(
                    UpdateConfig(release_url=f"{inproc_srv.base_url}/rel.tar.gz"),
                    cwd=nested_cwd,
                )
                self.assertEqual(res_api.plugin_target, plugin.resolve())
                self.assertTrue(colliding_pid_bak.is_dir())
                self.assertEqual((colliding_pid_bak / "concurrent.txt").read_text(encoding="utf-8"), "concurrent\n")

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}) as srv:
                # Two sequential subprocess self-updates from nested_cwd
                for run_idx in (1, 2):
                    proc = subprocess.run(
                        [
                            str(plugin / "scripts" / "agy-matt"),
                            "update",
                            "--release-url",
                            f"{srv.base_url}/rel.tar.gz",
                        ],
                        cwd=str(nested_cwd),
                        env=srv.subprocess_env(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, 0, msg=f"Run {run_idx} failed: {proc.stderr}")

            self.assertTrue(stale_bak_1.is_dir())
            self.assertEqual((stale_bak_1 / "keep.txt").read_text(encoding="utf-8"), "stale-99999\n")
            self.assertEqual(
                json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))["version"],
                "3.1.4",
            )
            self.assertEqual({p.name for p in plugin.iterdir()}, set(CANONICAL_ASSETS))

    def test_sec_02_symlink_confinement_rejects_escaping_and_allows_internal_symlinks(self) -> None:
        """
        [SEC-02]: Escaping relative/absolute symlinks (including symlinks to existing files
        outside staging_dir, symlinks to staging_root itself, and chained escaping symlinks)
        are rejected in validate_staged_bundle() and git-clone strategy before atomic swap,
        while valid internal relative symlinks inside staging_dir remain permitted.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            UpdateValidationError,
            run_self_update,
            validate_staged_bundle,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            outside_file = tmp / "outside_secret.txt"
            outside_file.write_text("SECRET_TOKEN\n", encoding="utf-8")
            outside_dir = tmp / "outside_dir"
            outside_dir.mkdir()
            (outside_dir / "secret.md").write_text("SECRET_DIR\n", encoding="utf-8")
            outside_manifest = tmp / "outside_plugin.json"
            outside_manifest.write_text('{"name":"agy-matt","version":"9.9.9"}\n', encoding="utf-8")

            # (a) validate_staged_bundle rejects escaping symlinks to existing host files/dirs
            rel_escape_to_outside = os.path.relpath(outside_file, tmp)
            cases: list[tuple[str, str, str, type[UpdateError]]] = [
                ("top_asset_abs", "icon.png", str(outside_file), UpdateError),
                ("nested_file_abs", "skills/tdd/leak.md", str(outside_file), UpdateError),
                ("nested_file_rel", "skills/tdd/leak_rel.md", f"../../../{rel_escape_to_outside}", UpdateError),
                ("nested_dir_abs", "skills/ext_dir", str(outside_dir), UpdateError),
                ("self_staging_root", "skills/self_root", "..", UpdateError),
                ("manifest_abs", "plugin.json", str(outside_manifest), UpdateValidationError),
            ]
            for label, rel_link, target, exc_cls in cases:
                with self.subTest(case=label):
                    bundle = _create_9_asset_tree(tmp / f"bundle-{label}")
                    link_path = bundle / rel_link
                    if link_path.exists() or link_path.is_symlink():
                        link_path.unlink()
                    link_path.symlink_to(target)
                    with self.assertRaises(exc_cls):
                        validate_staged_bundle(bundle)

            # Chained relative symlink escaping staging_dir
            chain_bundle = _create_9_asset_tree(tmp / "bundle-chain")
            (chain_bundle / "skills" / "hop2").symlink_to(f"../../{rel_escape_to_outside}")
            (chain_bundle / "skills" / "tdd" / "hop1").symlink_to("../hop2")
            with self.assertRaises(UpdateError):
                validate_staged_bundle(chain_bundle)

            # (b) Valid internal relative symlinks inside staging_dir are allowed
            internal_bundle = _create_9_asset_tree(tmp / "bundle-internal")
            (internal_bundle / "skills" / "tdd" / "rules_ref.md").symlink_to("../../rules/AGENTS.md")
            meta = validate_staged_bundle(internal_bundle)
            self.assertEqual(meta["version"], "1.2.3")

            # (c) git-clone strategy passes '--' and rejects escaping symlinks before atomic_swap_bundle
            ws = tmp / "ws-git-sec02"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")
            (plugin / "SENTINEL.txt").write_text("intact\n", encoding="utf-8")

            malicious_clone_src = _create_9_asset_tree(tmp / "clone-evil-src", version="2.0.0")
            (malicious_clone_src / "skills" / "tdd" / "leak.md").symlink_to(str(outside_file))

            bin_dir = tmp / "bin-sec02"
            bin_dir.mkdir()
            gh_fail = bin_dir / "gh"
            gh_fail.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
            os.chmod(gh_fail, 0o755)

            git_args_file = tmp / "git_args.json"
            git_shim = bin_dir / "git"
            git_shim.write_text(
                f"#!/usr/bin/env python3\n"
                f"import json, shutil, sys\n"
                f"with open({str(git_args_file)!r}, 'w', encoding='utf-8') as f:\n"
                f"    json.dump(sys.argv[1:], f)\n"
                f"if len(sys.argv) >= 2 and sys.argv[1] == 'clone':\n"
                f"    shutil.copytree({str(malicious_clone_src)!r}, sys.argv[-1], symlinks=True)\n"
                f"    sys.exit(0)\n"
                f"sys.exit(1)\n",
                encoding="utf-8",
            )
            os.chmod(git_shim, 0o755)

            with _FixtureHTTPServer({}, in_process=True) as srv:
                old_path = os.environ.get("PATH", "")
                with mock.patch.dict(os.environ, {"PATH": f"{bin_dir}:{old_path}"}):
                    with self.assertRaises(UpdateError):
                        run_self_update(UpdateConfig(root=ws, base_url=srv.base_url))

            recorded_args = json.loads(git_args_file.read_text(encoding="utf-8"))
            self.assertIn("--", recorded_args)
            self.assertEqual(recorded_args[recorded_args.index("--") + 1], f"{srv.base_url}/satriyabajuhitam/agy-matt.git")
            self.assertEqual((plugin / "SENTINEL.txt").read_text(encoding="utf-8"), "intact\n")
            self.assertEqual(
                json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))["version"],
                "1.0.0",
            )

    def test_edge_parity_03_upgrade_cleans_legacy_hooks_and_schemas(self) -> None:
        """
        [EDGE-PARITY-03]: Idempotent 9-asset upgrade via run_self_update() replaces a legacy
        11-asset bundle (containing hooks/ and schemas/) with a clean 9-asset bundle with zero
        residual hooks/ or schemas/, zero broken symlinks, zero __pycache__, and intact live state.
        """
        from scripts.agy_matt.updater import UpdateConfig, run_self_update

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ws = tmp / "consumer-ws"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0", include_legacy_hooks_schemas=True)
            self.assertTrue((plugin / "hooks" / "research-cache.sh").is_file())
            self.assertTrue((plugin / "schemas" / "workflow-schema.json").is_file())

            live_state = ws / ".scratch" / "feat" / "state.json"
            live_state.parent.mkdir(parents=True)
            live_state.write_text('{"ticket": "03"}\n', encoding="utf-8")

            # Source archive that still contains legacy hooks/ and schemas/ + __pycache__
            new_tree = _create_9_asset_tree(
                tmp / "src-with-legacy",
                version="2.0.0",
                include_authoring_clutter=True,
                include_legacy_hooks_schemas=True,
            )
            release_tgz = _build_tar_gz_bytes(new_tree)

            with _FixtureHTTPServer({"/rel.tar.gz": release_tgz}, in_process=True) as srv:
                res = run_self_update(
                    UpdateConfig(root=ws, release_url=f"{srv.base_url}/rel.tar.gz")
                )

            self.assertEqual(res.asset_count, 9)
            self.assertEqual(res.assets, CANONICAL_ASSETS)
            self.assertEqual({p.name for p in plugin.iterdir()}, set(CANONICAL_ASSETS))
            self.assertFalse((plugin / "hooks").exists())
            self.assertFalse((plugin / "schemas").exists())
            self.assertFalse(list(plugin.rglob("__pycache__")))
            self.assertFalse(list(plugin.rglob("*.pyc")))
            self.assertEqual(live_state.read_text(encoding="utf-8"), '{"ticket": "03"}\n')

    def test_trans_01_in_process_mock_opener_redirects_timeouts_and_zero_sockets(self) -> None:
        """
        [TRANS-01]: In-process urllib mock opener serves 200, 301/302 redirects through unmodified
        _SafeRedirectHandler, 404/500 HTTPError, and delay_seconds > timeout socket.timeout
        without opening any 127.0.0.1 listening socket.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            _SafeRedirectHandler,
            run_self_update,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src_tree = _create_9_asset_tree(tmp / "src-trans01", version="4.0.0")
            release_tgz = _build_tar_gz_bytes(src_tree)
            ws = tmp / "ws-trans01"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")

            def _forbid_socket(*args: object, **kwargs: object) -> object:
                raise AssertionError("in-process transport must not open sockets")

            with mock.patch("socket.socket", side_effect=_forbid_socket):
                with _FixtureHTTPServer(
                    {
                        "/latest.tar.gz": 500,
                        "/redirect-branch.tar.gz": (302, "http://127.0.0.1:0/final.tar.gz"),
                    },
                    in_process=True,
                ) as srv:
                    srv.routes["/redirect-branch.tar.gz"] = (302, f"{srv.base_url}/final.tar.gz")
                    srv.routes["/final.tar.gz"] = release_tgz
                    res = run_self_update(
                        UpdateConfig(
                            root=ws,
                            release_url=f"{srv.base_url}/latest.tar.gz",
                            branch_url=f"{srv.base_url}/redirect-branch.tar.gz",
                        )
                    )
                    self.assertEqual(res.strategy, "branch")
                    self.assertEqual(res.version, "4.0.0")
                    self.assertEqual(res.asset_count, 9)
                    self.assertEqual(
                        srv.requests,
                        ["/latest.tar.gz", "/redirect-branch.tar.gz", "/final.tar.gz"],
                    )

                    # Distinct openers must keep isolated .parent references so a later opener cannot disable _SafeRedirectHandler.
                    srv.routes["/redir-unsafe-ftp"] = (302, "ftp://example.com/a.tar.gz")
                    safe_opener = urllib.request.build_opener(_SafeRedirectHandler())
                    _other_opener = urllib.request.build_opener()
                    with self.assertRaises(UpdateError) as opener_ctx:
                        safe_opener.open(f"{srv.base_url}/redir-unsafe-ftp", timeout=1.0)
                    self.assertIn("non-http(s)", str(opener_ctx.exception))

                with _FixtureHTTPServer(
                    {"/timeout.tar.gz": release_tgz}, delay_seconds=5.0, in_process=True
                ) as slow_srv:
                    with self.assertRaises(UpdateError):
                        run_self_update(
                            UpdateConfig(
                                root=ws,
                                release_url=f"{slow_srv.base_url}/timeout.tar.gz",
                                branch_url=f"{slow_srv.base_url}/missing.tar.gz",
                                connect_timeout=1,
                                max_time=1,
                            )
                        )
                    self.assertEqual(slow_srv.requests, ["/timeout.tar.gz", "/missing.tar.gz"])

    def test_err_trans_01_url_scheme_and_redirect_security_invariants_unweakened(self) -> None:
        """
        [ERR-TRANS-01]: Production updater.py rejects file://, ftp://, and HTTP 301/302 redirects
        to file:///etc/passwd or ftp:// through unmodified _validate_http_url() and
        _SafeRedirectHandler with zero production bypass hooks.
        """
        from scripts.agy_matt.updater import (
            UpdateConfig,
            UpdateError,
            UpdateValidationError,
            run_self_update,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ws = tmp / "ws-err-trans01"
            plugin = ws / ".agents" / "plugins" / "agy-matt"
            _create_9_asset_tree(plugin, version="1.0.0")
            sentinel = plugin / "SECURITY_SENTINEL.txt"
            sentinel.write_text("unmodified\n", encoding="utf-8")

            with _FixtureHTTPServer(
                {
                    "/redir-file-302": (302, "file:///etc/passwd"),
                    "/redir-file-301": (301, "file:///etc/passwd"),
                    "/redir-ftp": (302, "ftp://example.com/a.tar.gz"),
                },
                in_process=True,
            ) as srv:
                for bad_url in ("file:///tmp/agy-matt.tar.gz", "ftp://example.com/a.tar.gz"):
                    with self.subTest(bad_url=bad_url):
                        with self.assertRaises(UpdateValidationError):
                            run_self_update(UpdateConfig(root=ws, release_url=bad_url))
                self.assertEqual(srv.requests, [])

                for label, route in (
                    ("file-302", "/redir-file-302"),
                    ("file-301", "/redir-file-301"),
                ):
                    with self.subTest(redirect=label):
                        with self.assertRaises(UpdateError):
                            run_self_update(
                                UpdateConfig(
                                    root=ws,
                                    release_url=f"{srv.base_url}{route}",
                                    branch_url=f"{srv.base_url}/missing-branch.tar.gz",
                                )
                            )

                req_count_before_ftp = len(srv.requests)
                with self.subTest(redirect="ftp-302"):
                    with self.assertRaises(UpdateError) as ctx:
                        run_self_update(
                            UpdateConfig(
                                root=ws,
                                release_url=f"{srv.base_url}/redir-ftp",
                                branch_url=f"{srv.base_url}/never-reached-after-ftp.tar.gz",
                            )
                        )
                    self.assertIn("non-http(s)", str(ctx.exception))
                    self.assertEqual(srv.requests[req_count_before_ftp:], ["/redir-ftp"])

            self.assertEqual(sentinel.read_text(encoding="utf-8"), "unmodified\n")

    def test_trans_02_and_edge_trans_01_forced_sandbox_subprocess_transport_and_zero_temp_leaks(
        self,
    ) -> None:
        """
        [TRANS-02] & [EDGE-TRANS-01]: Forced AGY_TEST_FORCE_SANDBOX_TRANSPORT=1 activates the
        test-only PYTHONPATH sitecustomize.py transport for CLI subprocesses, installs clean
        9-asset bundles on 200 OK and valid 302 redirects, rejects unsafe redirects, preserves
        prior bundles on 404/timeout, records exact request logs even after teardown, and removes
        all temp transport artifacts on exit.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src_tree = _create_9_asset_tree(tmp / "src-edge", version="5.0.0")
            release_tgz = _build_tar_gz_bytes(src_tree)

            with mock.patch.dict(os.environ, {"AGY_TEST_FORCE_SANDBOX_TRANSPORT": "1"}):
                self.assertFalse(_probe_loopback_http())

                ws_ok = tmp / "ws-ok"
                plugin_ok = ws_ok / ".agents" / "plugins" / "agy-matt"
                _create_9_asset_tree(plugin_ok, version="1.0.0")
                with _FixtureHTTPServer({"/agy-matt.tar.gz": release_tgz}) as srv_ok:
                    self.assertEqual(srv_ok.transport_mode, "sandbox-sitecustomize")
                    temp_dir_ok = srv_ok.transport_temp_dir
                    self.assertIsNotNone(temp_dir_ok)
                    assert temp_dir_ok is not None
                    self.assertTrue(temp_dir_ok.is_dir())
                    proc_ok = subprocess.run(
                        [
                            str(AGY_MATT_BIN),
                            "update",
                            "--root",
                            str(ws_ok),
                            "--release-url",
                            f"{srv_ok.base_url}/agy-matt.tar.gz",
                        ],
                        cwd=str(ws_ok),
                        env=srv_ok.subprocess_env(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
                    self.assertEqual(srv_ok.requests, ["/agy-matt.tar.gz"])
                self.assertFalse(temp_dir_ok.exists())
                self.assertEqual(srv_ok.requests, ["/agy-matt.tar.gz"])
                self.assertEqual({p.name for p in plugin_ok.iterdir()}, set(CANONICAL_ASSETS))
                self.assertEqual(
                    json.loads((plugin_ok / "plugin.json").read_text(encoding="utf-8"))["version"],
                    "5.0.0",
                )

                ws_redir = tmp / "ws-redir"
                plugin_redir = ws_redir / ".agents" / "plugins" / "agy-matt"
                _create_9_asset_tree(plugin_redir, version="1.0.0")
                with _FixtureHTTPServer({}) as srv_redir:
                    temp_dir_redir = srv_redir.transport_temp_dir
                    assert temp_dir_redir is not None
                    srv_redir.routes["/redir-ok"] = (302, f"{srv_redir.base_url}/final.tar.gz")
                    srv_redir.routes["/final.tar.gz"] = release_tgz
                    srv_redir.routes["/redir-file"] = (302, "file:///etc/passwd")
                    srv_redir.routes["/redir-ftp"] = (302, "ftp://example.com/a.tar.gz")

                    proc_redir_ok = subprocess.run(
                        [
                            str(AGY_MATT_BIN),
                            "update",
                            "--root",
                            str(ws_redir),
                            "--release-url",
                            f"{srv_redir.base_url}/redir-ok",
                        ],
                        cwd=str(ws_redir),
                        env=srv_redir.subprocess_env(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_redir_ok.returncode, 0, msg=proc_redir_ok.stderr)

                    proc_redir_file = subprocess.run(
                        [
                            str(AGY_MATT_BIN),
                            "update",
                            "--root",
                            str(ws_redir),
                            "--release-url",
                            f"{srv_redir.base_url}/redir-file",
                            "--branch-url",
                            f"{srv_redir.base_url}/missing-branch.tar.gz",
                        ],
                        cwd=str(ws_redir),
                        env=srv_redir.subprocess_env(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_redir_file.returncode, 1)

                    proc_redir_ftp = subprocess.run(
                        [
                            str(AGY_MATT_BIN),
                            "update",
                            "--root",
                            str(ws_redir),
                            "--release-url",
                            f"{srv_redir.base_url}/redir-ftp",
                            "--branch-url",
                            f"{srv_redir.base_url}/never-reached.tar.gz",
                        ],
                        cwd=str(ws_redir),
                        env=srv_redir.subprocess_env(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_redir_ftp.returncode, 1)
                    self.assertIn("non-http(s)", proc_redir_ftp.stderr)
                self.assertFalse(temp_dir_redir.exists())
                self.assertEqual(
                    srv_redir.requests,
                    ["/redir-ok", "/final.tar.gz", "/redir-file", "/missing-branch.tar.gz", "/redir-ftp"],
                )

                ws_404 = tmp / "ws-404"
                plugin_404 = ws_404 / ".agents" / "plugins" / "agy-matt"
                _create_9_asset_tree(plugin_404, version="1.0.0")
                (plugin_404 / "KEEP_ME.txt").write_text("preserved\n", encoding="utf-8")
                with _FixtureHTTPServer({}) as srv_404:
                    temp_dir_404 = srv_404.transport_temp_dir
                    assert temp_dir_404 is not None
                    proc_404 = subprocess.run(
                        [
                            str(AGY_MATT_BIN),
                            "update",
                            "--root",
                            str(ws_404),
                            "--release-url",
                            f"{srv_404.base_url}/nonexistent-404.tar.gz",
                            "--branch-url",
                            f"{srv_404.base_url}/nonexistent-branch-404.tar.gz",
                        ],
                        cwd=str(ws_404),
                        env=srv_404.subprocess_env(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_404.returncode, 1)
                    self.assertEqual(
                        srv_404.requests,
                        ["/nonexistent-404.tar.gz", "/nonexistent-branch-404.tar.gz"],
                    )
                self.assertFalse(temp_dir_404.exists())
                self.assertEqual((plugin_404 / "KEEP_ME.txt").read_text(encoding="utf-8"), "preserved\n")

                ws_sub = tmp / "ws-sub"
                sub_plugin = ws_sub / ".agents" / "plugins" / "agy-matt"
                _create_9_asset_tree(sub_plugin, version="1.0.0")
                (sub_plugin / ".git").write_text("gitdir: ../../.git/modules/agy-matt\n", encoding="utf-8")
                with _FixtureHTTPServer({"/agy-matt.tar.gz": release_tgz}) as srv_sub:
                    temp_dir_sub = srv_sub.transport_temp_dir
                    assert temp_dir_sub is not None
                    proc_sub = subprocess.run(
                        [
                            str(AGY_MATT_BIN),
                            "update",
                            "--root",
                            str(ws_sub),
                            "--release-url",
                            f"{srv_sub.base_url}/agy-matt.tar.gz",
                        ],
                        cwd=str(ws_sub),
                        env=srv_sub.subprocess_env(),
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc_sub.returncode, 1)
                    self.assertEqual(srv_sub.requests, [])
                self.assertFalse(temp_dir_sub.exists())


if __name__ == "__main__":
    unittest.main()
