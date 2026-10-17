#!/usr/bin/env python3
"""
Unit and behavioral tests for the Antigravity Report Preview Server.
Tests port allocation, HTTP handling, browser opener, timeout safeguards,
and daemon lifecycle management.
"""

import http.client
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure scripts/internal is importable
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts" / "internal"))

import report_server


class TestPortAllocation(unittest.TestCase):
    """Tests dynamic sequential port allocation."""

    def test_find_available_port_returns_start_port_if_free(self):
        port = report_server.find_available_port(start_port=4180, max_attempts=5)
        self.assertGreaterEqual(port, 4180)

    def test_find_available_port_increments_when_port_busy(self):
        # Occupy a port temporarily
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", 4185))
            sock.listen(1)

            # Requesting 4185 should increment to 4186 or next free
            next_port = report_server.find_available_port(start_port=4185, max_attempts=5)
            self.assertGreater(next_port, 4185)


class TestLanIpDetection(unittest.TestCase):
    """Tests LAN IP detection."""

    def test_get_lan_ip_returns_valid_ipv4_string(self):
        ip = report_server.get_lan_ip()
        self.assertIsInstance(ip, str)
        parts = ip.split(".")
        self.assertEqual(len(parts), 4)
        for part in parts:
            self.assertTrue(0 <= int(part) <= 255)


class TestBrowserLauncher(unittest.TestCase):
    """Tests cross-platform browser opening cascade and --no-open."""

    def test_no_open_flag_suppresses_launch(self):
        msg, launched = report_server.launch_browser("http://localhost:4173/", no_open=True)
        self.assertFalse(launched)
        self.assertIn("no-open", msg)

    @patch("shutil.which")
    @patch("subprocess.Popen")
    def test_prefers_wslview_when_available(self, mock_popen, mock_which):
        def which_side_effect(cmd):
            if cmd == "wslview":
                return "/usr/bin/wslview"
            return None

        mock_which.side_effect = which_side_effect
        msg, launched = report_server.launch_browser("http://localhost:4173/test.html", no_open=False)
        self.assertTrue(launched)
        self.assertIn("wslview", msg)
        mock_popen.assert_called_once()
        self.assertIn("wslview", mock_popen.call_args[0][0][0])

    @patch("shutil.which")
    @patch("subprocess.Popen")
    def test_falls_back_to_explorer_when_wslview_missing(self, mock_popen, mock_which):
        def which_side_effect(cmd):
            if cmd == "explorer.exe":
                return "/mnt/c/Windows/explorer.exe"
            return None

        mock_which.side_effect = which_side_effect
        msg, launched = report_server.launch_browser("http://localhost:4173/test.html", no_open=False)
        self.assertTrue(launched)
        self.assertIn("explorer.exe", msg)
        mock_popen.assert_called_once()


class TestCliArgumentParser(unittest.TestCase):
    """Tests CLI argument parsing and defaults."""

    def test_default_arguments(self):
        args = report_server.parse_args(["/path/to/report.html"])
        self.assertEqual(args.target, "/path/to/report.html")
        self.assertEqual(args.port, 4173)
        self.assertEqual(args.timeout, 600)
        self.assertFalse(args.no_open)
        self.assertFalse(args.daemon)
        self.assertFalse(args.stop)

    def test_custom_flags(self):
        args = report_server.parse_args([
            "--port", "5000",
            "--timeout", "300",
            "--no-open",
            "--daemon",
            "/path/to/dir"
        ])
        self.assertEqual(args.port, 5000)
        self.assertEqual(args.timeout, 300)
        self.assertTrue(args.no_open)
        self.assertTrue(args.daemon)
        self.assertEqual(args.target, "/path/to/dir")

    def test_no_timeout_flag(self):
        args = report_server.parse_args(["--no-timeout", "/path/to/report.html"])
        self.assertEqual(args.timeout, 0)

    def test_stop_flag_requires_no_target(self):
        args = report_server.parse_args(["--stop"])
        self.assertTrue(args.stop)


class TestHttpServerBehavior(unittest.TestCase):
    """Tests HTTP request handling, redirects, and MIME types."""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.test_dir.name)
        # Create test HTML, CSS, and JS files
        (self.test_path / "report.html").write_text("<!DOCTYPE html><html><body>Report OK</body></html>", encoding="utf-8")
        (self.test_path / "style.css").write_text("body { color: red; }", encoding="utf-8")
        (self.test_path / "app.js").write_text("console.log('hello');", encoding="utf-8")

        # Start server in background thread
        self.port = report_server.find_available_port(start_port=4200)
        self.server = report_server.create_server(
            target_path=str(self.test_path / "report.html"),
            port=self.port,
            timeout=600,
        )
        self.server_thread = report_server.threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        time.sleep(0.1)

    def tearDown(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        self.test_dir.cleanup()

    def test_get_root_serves_or_redirects_to_target_html(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.request("GET", "/")
        resp = conn.getresponse()
        # Either 200 with report content or 302/307 redirect to /report.html
        if resp.status in (301, 302, 307, 308):
            self.assertIn("report.html", resp.getheader("Location"))
        else:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
            self.assertIn("Report OK", body)
        conn.close()

    def test_get_direct_file_returns_correct_mime_and_body(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.request("GET", "/report.html")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        content_type = resp.getheader("Content-Type")
        self.assertIn("text/html", content_type)
        body = resp.read().decode("utf-8")
        self.assertIn("Report OK", body)
        conn.close()

    def test_get_css_returns_text_css(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.request("GET", "/style.css")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        self.assertIn("text/css", resp.getheader("Content-Type"))
        conn.close()

    def test_get_nonexistent_returns_404(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.request("GET", "/does-not-exist.html")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 404)
        conn.close()


class TestInactivityWatchdog(unittest.TestCase):
    """Tests idle timeout shutdown."""

    def test_watchdog_triggers_shutdown_after_timeout(self):
        shutdown_called = [False]

        def on_shutdown():
            shutdown_called[0] = True

        watchdog = report_server.InactivityWatchdog(timeout_seconds=0.3, on_timeout=on_shutdown)
        watchdog.start()
        time.sleep(0.5)
        self.assertTrue(shutdown_called[0])
        watchdog.stop()

    def test_activity_resets_watchdog_timer(self):
        shutdown_called = [False]

        def on_shutdown():
            shutdown_called[0] = True

        watchdog = report_server.InactivityWatchdog(timeout_seconds=0.4, on_timeout=on_shutdown)
        watchdog.start()
        time.sleep(0.2)
        watchdog.record_activity()  # reset timer
        time.sleep(0.2)
        self.assertFalse(shutdown_called[0])
        time.sleep(0.3)
        self.assertTrue(shutdown_called[0])
        watchdog.stop()


class TestDaemonAndCliIntegration(unittest.TestCase):
    """End-to-end integration tests using scripts/serve-report.sh and CLI runner."""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.test_path = Path(self.test_dir.name)
        self.html_file = self.test_path / "integration_report.html"
        self.html_file.write_text("<!DOCTYPE html><h1>Integration Test</h1>", encoding="utf-8")
        self.pid_file = self.test_path / "test_server.pid"
        self.serve_script = REPO_ROOT / "scripts" / "serve-report.sh"

    def tearDown(self):
        if self.pid_file.exists():
            try:
                pid = int(self.pid_file.read_text().strip())
                os.kill(pid, signal.SIGTERM)
            except (ValueError, ProcessLookupError):
                pass
        self.test_dir.cleanup()

    def test_serve_report_script_is_executable(self):
        self.assertTrue(self.serve_script.exists(), "scripts/serve-report.sh must exist")
        self.assertTrue(os.access(self.serve_script, os.X_OK), "scripts/serve-report.sh must be executable")

    def test_daemon_mode_starts_and_stops_cleanly(self):
        port = report_server.find_available_port(start_port=4250)

        # Start daemon
        cmd = [
            str(self.serve_script),
            "--daemon",
            "--no-open",
            "--port", str(port),
            "--timeout", "60",
            "--pid-file", str(self.pid_file),
            str(self.html_file),
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertEqual(result.returncode, 0, f"Daemon start failed: {result.stderr}")
        self.assertTrue(self.pid_file.exists(), "PID file should be created in daemon mode")
        self.assertIn("Antigravity Report Preview Server", result.stdout)
        self.assertIn(f":{port}/", result.stdout)

        # Wait briefly and verify HTTP access
        time.sleep(0.2)
        conn = http.client.HTTPConnection("127.0.0.1", port)
        conn.request("GET", "/integration_report.html")
        resp = conn.getresponse()
        self.assertEqual(resp.status, 200)
        body = resp.read().decode("utf-8")
        self.assertIn("Integration Test", body)
        conn.close()

        # Stop daemon
        stop_cmd = [
            str(self.serve_script),
            "--stop",
            "--pid-file", str(self.pid_file),
        ]
        stop_result = subprocess.run(stop_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertEqual(stop_result.returncode, 0, f"Daemon stop failed: {stop_result.stderr}")
        self.assertFalse(self.pid_file.exists(), "PID file should be cleaned up on stop")


class TestSignalBindingAndDaemonHardening(unittest.TestCase):
    """Tests signal binding consolidation and daemon error handling."""

    def test_bind_shutdown_signals_registers_sigint_and_sigterm(self):
        """Verifies _bind_shutdown_signals registers handlers and executes cleanly."""
        server_mock = MagicMock()
        server_mock.watchdog = MagicMock()
        extra_called = [False]

        with patch("signal.signal") as mock_signal:
            handler = report_server._bind_shutdown_signals(
                server_mock,
                on_shutdown_extra=lambda: extra_called.__setitem__(0, True),
            )
            self.assertTrue(callable(handler))
            self.assertEqual(mock_signal.call_count, 2)
            registered_signals = [call[0][0] for call in mock_signal.call_args_list]
            self.assertIn(signal.SIGINT, registered_signals)
            self.assertIn(signal.SIGTERM, registered_signals)

            with patch("threading.Thread") as mock_thread:
                handler(signal.SIGTERM, None)
                self.assertTrue(extra_called[0])
                server_mock.watchdog.stop.assert_called_once()
                mock_thread.assert_called_once()

    def test_daemon_logs_unhandled_exception_to_stderr(self):
        """Verifies daemon child loop logs unhandled exceptions to sys.stderr before unlinking PID."""
        pid_file = MagicMock()
        with patch.object(report_server, "create_server", side_effect=RuntimeError("Simulated server failure")):
            with patch("sys.stderr.write") as mock_stderr_write:
                with patch("sys.exit") as mock_exit:
                    report_server.run_daemon_child(
                        target_path="/test",
                        port=4173,
                        host="0.0.0.0",
                        timeout=60,
                        pid_file=pid_file,
                    )
                    self.assertTrue(any("Simulated server failure" in str(c) for c in mock_stderr_write.call_args_list))
                    pid_file.unlink.assert_called_with(missing_ok=True)
                    mock_exit.assert_called_once_with(1)


if __name__ == "__main__":
    unittest.main()
