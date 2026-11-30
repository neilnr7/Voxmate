
import subprocess
import time
import os
import socket
import threading
from pathlib import Path

import requests
from services.app_paths import bundle_dir, data_dir, model_dir, server_path, setup_configured


class LLMManager:
    def __init__(
        self,
        model="Qwen/Qwen3-1.7B-GGUF:Q8_0",
        port=8082,
        startup_timeout=180,
        n_gpu_layers=99,
        ctx_size=16384,
        parallel=1,
        flash_attn="on",
        reasoning="off"
    ):
        self.model = model
        self.port = port
        self.startup_timeout = startup_timeout
        self.n_gpu_layers = n_gpu_layers
        self.ctx_size = ctx_size
        self.parallel = parallel
        self.flash_attn = flash_attn
        self.reasoning = reasoning
        self.configured = setup_configured()
        self.cancelled = threading.Event()
        if self.configured:
            # A private loopback port avoids attaching to an unrelated service.
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                self.port = reservation.getsockname()[1]
            port = self.port

        self.base_url = f"http://127.0.0.1:{port}"
        os.environ["VOXMATE_LLM_URL"] = self.base_url

        self.process = None
        self.log_file = None
        self.started_by_us = False

        self.project_root = Path(__file__).resolve().parent.parent
        self.log_path = data_dir() / "logs" / "llama-server.log"
        
    def get_status(self):
        """Return the current LLM server status."""

        if self.is_running():
            return "running"

        if self.started_by_us and self.process:
            if self.process.poll() is not None:
                return "crashed"

        return "unavailable"

    def is_running(self):
        """Check whether a llama-server is responding."""

        if self.configured and (self.process is None or self.process.poll() is not None):
            return False

        try:
            response = requests.get(
                f"{self.base_url}/health",
                timeout=2,
                proxies={"http": "", "https": ""},
            )

            return response.status_code == 200

        except requests.RequestException:
            return False

    def start(self):
        """
        Start llama-server if it is not already running.
        Wait until its health endpoint responds.
        """

        if not self.configured and self.is_running():
            print("LLM server is already running.")
            return True

        command = [
            "llama-server",
            "-hf", self.model,
            "--port", str(self.port),
            "-ngl", str(self.n_gpu_layers),
            "-c", str(self.ctx_size),
            "-np", str(self.parallel),
            "--flash-attn", self.flash_attn,
            "--reasoning", self.reasoning
        ]
        if self.configured:
            executable = server_path()
            models = list(model_dir("llm").glob("*.gguf"))
            if executable is None or not models:
                raise RuntimeError("Local runtime/model is missing. Restart VoxMate with --setup to repair it.")
            # Preserve context, parallelism and reasoning settings; CPU build needs no GPU driver.
            command = [str(executable), "-m", str(models[0]), "--host", "127.0.0.1",
                       "--port", str(self.port), "-ngl", "0", "-c", str(self.ctx_size),
                       "-np", str(self.parallel), "--flash-attn", self.flash_attn,
                       "--reasoning", self.reasoning]
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                    raise RuntimeError("The selected local port became busy. Please restart VoxMate.")

        try:
            print("Starting VoxMate LLM server...")

            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_file = open(
                self.log_path,
                "a",
                encoding="utf-8"
            )

            self.process = subprocess.Popen(
                command,
                cwd=executable.parent if self.configured else self.project_root,
                stdin=subprocess.DEVNULL,
                stdout=self.log_file,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PATH": os.pathsep.join([
                    str(bundle_dir()), str(bundle_dir() / "PySide6"),
                    os.environ.get("PATH", "")])},
                creationflags=subprocess.CREATE_NO_WINDOW
            )

            self.started_by_us = True

        except FileNotFoundError:
            self._close_log()
            raise RuntimeError(
                "llama-server was not found. "
                "Make sure it is installed and available in PATH."
            )

        except Exception:
            self._close_log()
            raise

        start_time = time.time()

        while time.time() - start_time < self.startup_timeout:
            if self.cancelled.is_set():
                self.stop()
                raise RuntimeError("LLM startup cancelled.")

            if self.process.poll() is not None:
                self._close_log()
                raise RuntimeError(
                    "llama-server stopped unexpectedly. "
                    f"Check the log file: {self.log_path}"
                )

            if self.is_running() and self.process.poll() is None:
                print("LLM server is ready.")
                return True

            self.cancelled.wait(1)

        self.stop()

        raise TimeoutError(
            "LLM server did not become ready in time. "
            f"Check the log file: {self.log_path}"
        )

    def stop(self):
        """
        Stop only the server process started by this manager.
        Never terminate an externally started server.
        """

        if not self.started_by_us:
            print("Leaving externally started LLM server untouched.")
            return

        if self.process and self.process.poll() is None:
            print("Stopping VoxMate LLM server...")

            self.process.terminate()

            try:
                self.process.wait(timeout=10)

            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

        self.process = None
        self.started_by_us = False

        self._close_log()

    def cancel_start(self):
        self.cancelled.set()

    def _close_log(self):
        if self.log_file:
            self.log_file.close()
            self.log_file = None
