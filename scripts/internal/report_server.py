#!/usr/bin/env python3
"""
Antigravity Report Preview Server
Zero-dependency local HTTP preview server for generated architecture reports
and UI prototypes. Binds to 0.0.0.0, allocates sequential free ports, launches
host browsers across WSL2/Linux/macOS, and provides idle timeout safeguards.
"""

import argparse
import http.server
import os
import pathlib
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from typing import Optional, Tuple


def find_available_port(start_port: int = 4173, max_attempts: int = 50, host: str = "0.0.0.0") -> int:
    """Finds the first available port starting from start_port sequentially."""
    for port in range(start_port, start_port + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise OSError(f"No available port found in range {start_port}-{start_port + max_attempts - 1}")


def get_lan_ip() -> str:
    """Determines the primary local network IPv4 address."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Does not actually send data over the wire
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def launch_browser(url: str, no_open: bool = False) -> Tuple[str, bool]:
    """Attempts to launch the host browser using platform-aware openers."""
    if no_open:
        return "Skipped (--no-open)", False

    # Opener cascade prioritized for WSL2, Windows host, Linux desktop, macOS
    openers = ["wslview", "explorer.exe", "xdg-open", "open"]
    for cmd in openers:
        executable = shutil.which(cmd)
        if executable:
            try:
                subprocess.Popen(
                    [executable, url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return f"Opened via {cmd}", True
            except Exception:
                continue

    # Fallback to Python standard webbrowser
    try:
        webbrowser.open(url)
        return "Opened via python webbrowser", True
    except Exception as e:
        return f"Browser launch failed ({e})", False


class InactivityWatchdog:
    """Monitors server inactivity and triggers a callback when idle limit is reached."""

    def __init__(self, timeout_seconds: float, on_timeout):
        self.timeout_seconds = timeout_seconds
        self.on_timeout = on_timeout
        self.last_activity = time.time()
        self.stop_event = threading.Event()
        self.thread: Optional[threading.Thread] = None

    def record_activity(self):
        """Resets the inactivity timer to current time."""
        self.last_activity = time.time()

    def start(self):
        if self.timeout_seconds <= 0:
            return
        self.thread = threading.Thread(target=self._run, daemon=True, name="inactivity-watchdog")
        self.thread.start()

    def stop(self):
        self.stop_event.set()

    def _run(self):
        check_interval = min(0.5, max(0.05, self.timeout_seconds / 5.0))
        while not self.stop_event.is_set():
            if self.stop_event.wait(timeout=check_interval):
                break
            idle = time.time() - self.last_activity
            if idle >= self.timeout_seconds:
                self.on_timeout()
                break


class ReportHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Custom request handler that updates the inactivity watchdog and supports root file mapping."""

    server: "ReportServer"

    def __init__(self, *args, directory=None, **kwargs):
        super().__init__(*args, directory=directory, **kwargs)

    def do_GET(self):
        if hasattr(self.server, "watchdog") and self.server.watchdog:
            self.server.watchdog.record_activity()

        parsed_url = urllib.parse.urlsplit(self.path)
        path = parsed_url.path

        # If a single file was targeted and user visits root /
        if self.server.target_file_name and (path == "/" or path == ""):
            self.send_response(302)
            query = f"?{parsed_url.query}" if parsed_url.query else ""
            self.send_header("Location", f"/{self.server.target_file_name}{query}")
            self.end_headers()
            return

        super().do_GET()

    def end_headers(self):
        # Enable CORS for local prototypes and hot module reload simulations
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        super().end_headers()

    def guess_type(self, path):
        mtype = super().guess_type(path)
        if mtype.startswith("text/") or mtype in ("application/javascript", "application/json"):
            if "charset=" not in mtype:
                mtype += "; charset=utf-8"
        return mtype

    def log_message(self, format, *args):
        # Suppress verbose HTTP log lines unless debug is active
        if os.environ.get("ANTIGRAVITY_DEBUG"):
            super().log_message(format, *args)


class ReportServer(http.server.ThreadingHTTPServer):
    """Threaded HTTP server with target file tracking and inactivity watchdog."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, RequestHandlerClass, target_file_name: Optional[str] = None):
        super().__init__(server_address, RequestHandlerClass)
        self.target_file_name = target_file_name
        self.watchdog: Optional[InactivityWatchdog] = None


def create_server(target_path: str, port: int, timeout: int = 600, host: str = "0.0.0.0") -> ReportServer:
    """Creates a configured ReportServer instance."""
    resolved = pathlib.Path(target_path).resolve()
    if resolved.is_file():
        serve_dir = str(resolved.parent)
        target_file_name = resolved.name
    elif resolved.is_dir():
        serve_dir = str(resolved)
        target_file_name = None
    else:
        raise FileNotFoundError(f"Target path does not exist: {target_path}")

    handler_factory = lambda *args, **kwargs: ReportHTTPRequestHandler(
        *args, directory=serve_dir, **kwargs
    )

    server = ReportServer((host, port), handler_factory, target_file_name=target_file_name)

    if timeout > 0:
        def on_timeout():
            sys.stdout.write(f"\n[Preview Server] Idle timeout reached ({timeout}s). Shutting down.\n")
            sys.stdout.flush()
            threading.Thread(target=server.shutdown, daemon=True).start()

        watchdog = InactivityWatchdog(timeout_seconds=float(timeout), on_timeout=on_timeout)
        server.watchdog = watchdog
        watchdog.start()

    return server


def stop_daemon(pid_file: pathlib.Path) -> int:
    """Stops a running daemon instance recorded in pid_file."""
    if not pid_file.exists():
        sys.stdout.write(f"No active server PID file found at: {pid_file}\n")
        return 0

    try:
        content = pid_file.read_text(encoding="utf-8").strip()
        pid = int(content)
    except (ValueError, OSError) as e:
        sys.stderr.write(f"Error reading PID file {pid_file}: {e}\n")
        pid_file.unlink(missing_ok=True)
        return 1

    try:
        os.kill(pid, signal.SIGTERM)
        # Wait up to 3 seconds for clean exit
        for _ in range(30):
            try:
                os.kill(pid, 0)
                time.sleep(0.1)
            except OSError:
                break
        else:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        sys.stdout.write(f"Stopped Antigravity Report Preview Server (PID: {pid}).\n")
    except ProcessLookupError:
        sys.stdout.write(f"Server process (PID: {pid}) was not running.\n")
    except Exception as e:
        sys.stderr.write(f"Failed to terminate server (PID: {pid}): {e}\n")
        return 1
    finally:
        pid_file.unlink(missing_ok=True)

    return 0


def parse_args(argv=None):
    """Parses command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Antigravity Zero-Dependency Report Preview Server"
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Path to HTML report file or directory to serve",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=4173,
        help="Starting port number (default: 4173, increments if busy)",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Network interface to bind (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="Idle timeout in seconds (default: 600, 0 to disable)",
    )
    parser.add_argument(
        "--no-timeout",
        action="store_true",
        help="Disable automatic idle timeout shutdown",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Do not attempt to open browser on startup",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Run server as a background daemon process",
    )
    parser.add_argument(
        "--stop",
        action="store_true",
        help="Stop active background server daemon",
    )
    parser.add_argument(
        "--pid-file",
        default=None,
        help="Path to store daemon PID (default: .scratch/server.pid)",
    )

    args = parser.parse_args(argv)

    if args.no_timeout:
        args.timeout = 0

    return args


def _bind_shutdown_signals(server: "ReportServer", on_shutdown_extra=None):
    """Registers SIGINT and SIGTERM handlers to cleanly terminate the server."""
    def sig_handler(signum, frame):
        if on_shutdown_extra:
            try:
                on_shutdown_extra()
            except Exception:
                pass
        if server.watchdog:
            server.watchdog.stop()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)
    return sig_handler


def run_daemon_child(target_path: str, port: int, host: str, timeout: int, pid_file: pathlib.Path):
    """Executes the daemon server loop in the decoupled child process."""
    exit_code = 0
    try:
        server = create_server(target_path=target_path, port=port, timeout=timeout, host=host)
        _bind_shutdown_signals(server, on_shutdown_extra=lambda: pid_file.unlink(missing_ok=True))
        server.serve_forever()
    except Exception as exc:
        sys.stderr.write(f"Daemon error: {exc}\n")
        sys.stderr.flush()
        exit_code = 1
    finally:
        pid_file.unlink(missing_ok=True)
    sys.exit(exit_code)


def run_daemon_fork(target_path: str, port: int, host: str, timeout: int, pid_file: pathlib.Path, no_open: bool):
    """Forks into a background daemon process and records the PID."""
    pid_file.parent.mkdir(parents=True, exist_ok=True)

    # First fork
    try:
        pid = os.fork()
        if pid > 0:
            # Parent process returns
            return
    except OSError as e:
        sys.stderr.write(f"Fork #1 failed: {e}\n")
        sys.exit(1)

    # Decouple from parent environment
    os.setsid()
    os.umask(0)

    # Second fork
    try:
        pid = os.fork()
        if pid > 0:
            # First child exits
            sys.exit(0)
    except OSError as e:
        sys.stderr.write(f"Fork #2 failed: {e}\n")
        sys.exit(1)

    # In grandchild daemon process
    daemon_pid = os.getpid()
    pid_file.write_text(str(daemon_pid), encoding="utf-8")

    # Redirect standard file descriptors
    devnull = os.open(os.devnull, os.O_RDWR)
    os.dup2(devnull, sys.stdin.fileno())
    os.dup2(devnull, sys.stdout.fileno())
    os.dup2(devnull, sys.stderr.fileno())

    run_daemon_child(
        target_path=target_path,
        port=port,
        host=host,
        timeout=timeout,
        pid_file=pid_file,
    )


def main(argv=None) -> int:
    args = parse_args(argv)

    repo_root = pathlib.Path.cwd()
    default_pid_path = repo_root / ".scratch" / "server.pid"
    pid_file = pathlib.Path(args.pid_file).resolve() if args.pid_file else default_pid_path

    if args.stop:
        return stop_daemon(pid_file)

    if not args.target:
        sys.stderr.write("Error: missing target HTML report file or directory to serve.\n")
        sys.stderr.write("Usage: ./scripts/serve-report.sh [options] <path-to-html-or-dir>\n")
        return 1

    target_path = pathlib.Path(args.target).resolve()
    if not target_path.exists():
        sys.stderr.write(f"Error: target does not exist: {target_path}\n")
        return 1

    allocated_port = find_available_port(start_port=args.port, host=args.host)
    lan_ip = get_lan_ip()

    if target_path.is_file():
        file_subpath = target_path.name
    else:
        file_subpath = ""
    if file_subpath:
        local_url = f"http://localhost:{allocated_port}/{file_subpath}"
        network_url = f"http://{lan_ip}:{allocated_port}/{file_subpath}"
    else:
        local_url = f"http://localhost:{allocated_port}/"
        network_url = f"http://{lan_ip}:{allocated_port}/"

    browser_msg, _ = launch_browser(local_url, no_open=args.no_open)

    timeout_desc = f"{args.timeout}s (Auto-shutting down after {args.timeout // 60}m idle)" if args.timeout > 0 else "Disabled (--no-timeout)"

    sys.stdout.write("=== Antigravity Report Preview Server ===\n")
    sys.stdout.write(f"Serving target: {target_path}\n")
    sys.stdout.write(f"Local URL:      {local_url}\n")
    sys.stdout.write(f"Network URL:    {network_url}\n")
    sys.stdout.write(f"Timeout:        {timeout_desc}\n")
    sys.stdout.write(f"Browser:        {browser_msg}\n")
    sys.stdout.flush()

    if args.daemon:
        # Fork daemon
        pid_file.parent.mkdir(parents=True, exist_ok=True)
        # We start daemon process
        run_daemon_fork(
            target_path=str(target_path),
            port=allocated_port,
            host=args.host,
            timeout=args.timeout,
            pid_file=pid_file,
            no_open=args.no_open,
        )
        sys.stdout.write(f"Daemon started. Recorded PID to: {pid_file}\n")
        return 0

    # Interactive foreground server
    sys.stdout.write("Press Ctrl+C to stop the server.\n")
    sys.stdout.flush()

    server = create_server(
        target_path=str(target_path),
        port=allocated_port,
        timeout=args.timeout,
        host=args.host,
    )

    def on_foreground_shutdown():
        sys.stdout.write("\nShutting down preview server...\n")
        sys.stdout.flush()

    _bind_shutdown_signals(server, on_shutdown_extra=on_foreground_shutdown)

    try:
        server.serve_forever()
    finally:
        server.server_close()
        if server.watchdog:
            server.watchdog.stop()

    return 0


if __name__ == "__main__":
    sys.exit(main())
