"""Safe command execution wrapper enforcing shell=False, timeouts, and output caps."""

from __future__ import annotations

import logging
import os
import subprocess
import time
from dataclasses import dataclass
from typing import Literal

from app.core.config import get_settings
from app.security.allowlist import (
    ALLOWLISTED_COMMANDS,
    AllowlistedCommand,
    SecurityViolationError,
    resolve_trusted_binary,
)

logger = logging.getLogger("nexus.security.executor")

ExecStatus = Literal[
    "success",
    "missing_binary",
    "permission_denied",
    "timeout",
    "non_zero_exit",
    "rejected",
    "unsupported_os",
]


@dataclass
class CommandExecutionResult:
    command_id: str
    argv: list[str]
    status: ExecStatus
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    duration_ms: float = 0.0
    truncated: bool = False
    error_message: str | None = None


class SafeCommandExecutor:
    """Executes ONLY allowlisted read-only commands without a shell."""

    def __init__(self, timeout_sec: int | None = None, max_output_bytes: int | None = None) -> None:
        settings = get_settings()
        self._timeout_sec = timeout_sec or settings.command_timeout_sec
        self._max_output_bytes = max_output_bytes or settings.max_output_bytes

    def run(self, command_id: str, use_sudo: bool = False) -> CommandExecutionResult:
        """Execute an allowlisted command ID using subprocess.run(..., shell=False)."""
        if command_id not in ALLOWLISTED_COMMANDS:
            logger.warning("Blocked unauthorized command_id attempt: %s", command_id)
            raise SecurityViolationError(f"Command '{command_id}' is not in the NEXUS allowlist.")

        spec: AllowlistedCommand = ALLOWLISTED_COMMANDS[command_id]

        if os.name != "posix":
            return CommandExecutionResult(
                command_id=command_id,
                argv=[],
                status="unsupported_os",
                error_message=f"Linux utility '{spec.binary_name}' is unavailable on non-POSIX host ({os.name}).",
            )

        binary_path = resolve_trusted_binary(spec)
        if not binary_path:
            return CommandExecutionResult(
                command_id=command_id,
                argv=[],
                status="missing_binary",
                error_message=f"System utility '{spec.binary_name}' is not installed on this machine.",
            )

        argv: list[str]
        if use_sudo:
            settings = get_settings()
            if not spec.requires_root_or_sudo or not settings.enable_sudo_dmidecode:
                return CommandExecutionResult(
                    command_id=command_id,
                    argv=[],
                    status="rejected",
                    error_message="Privileged execution is disabled or not permitted for this command.",
                )
            sudo_path = settings.sudo_bin
            if not (os.path.isfile(sudo_path) and os.access(sudo_path, os.X_OK)):
                return CommandExecutionResult(
                    command_id=command_id,
                    argv=[],
                    status="missing_binary",
                    error_message=f"Configured sudo binary '{sudo_path}' not found.",
                )
            # -n ensures sudo never hangs waiting for an interactive password.
            argv = [sudo_path, "-n", binary_path, *spec.fixed_args]
        else:
            argv = [binary_path, *spec.fixed_args]

        timeout = min(self._timeout_sec, spec.timeout_sec)
        start = time.perf_counter()
        try:
            proc = subprocess.run(
                argv,
                shell=False,
                capture_output=True,
                timeout=timeout,
                check=False,
                env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "LANG": "C"},
            )
        except subprocess.TimeoutExpired:
            elapsed = (time.perf_counter() - start) * 1000.0
            logger.warning("Command '%s' timed out after %ss", command_id, timeout)
            return CommandExecutionResult(
                command_id=command_id,
                argv=argv,
                status="timeout",
                duration_ms=round(elapsed, 2),
                error_message=f"Command '{spec.binary_name}' timed out after {timeout}s.",
            )
        except PermissionError as exc:
            elapsed = (time.perf_counter() - start) * 1000.0
            return CommandExecutionResult(
                command_id=command_id,
                argv=argv,
                status="permission_denied",
                duration_ms=round(elapsed, 2),
                error_message=str(exc),
            )
        except OSError as exc:
            elapsed = (time.perf_counter() - start) * 1000.0
            return CommandExecutionResult(
                command_id=command_id,
                argv=argv,
                status="non_zero_exit",
                duration_ms=round(elapsed, 2),
                error_message=str(exc),
            )

        elapsed = (time.perf_counter() - start) * 1000.0
        raw_out = proc.stdout or b""
        raw_err = proc.stderr or b""
        truncated = len(raw_out) > self._max_output_bytes
        if truncated:
            raw_out = raw_out[: self._max_output_bytes]

        stdout_text = raw_out.decode("utf-8", errors="replace")
        stderr_text = raw_err[:16384].decode("utf-8", errors="replace")

        if proc.returncode != 0:
            lower_err = stderr_text.lower()
            if any(tok in lower_err for tok in ("permission denied", "operation not permitted", "password is required", "a password is required", "/dev/mem")):
                return CommandExecutionResult(
                    command_id=command_id,
                    argv=argv,
                    status="permission_denied",
                    stdout=stdout_text,
                    stderr=stderr_text,
                    exit_code=proc.returncode,
                    duration_ms=round(elapsed, 2),
                    truncated=truncated,
                    error_message=stderr_text.strip() or "Insufficient privileges for hardware inspection.",
                )
            return CommandExecutionResult(
                command_id=command_id,
                argv=argv,
                status="non_zero_exit",
                stdout=stdout_text,
                stderr=stderr_text,
                exit_code=proc.returncode,
                duration_ms=round(elapsed, 2),
                truncated=truncated,
                error_message=stderr_text.strip() or f"Exited with status {proc.returncode}.",
            )

        return CommandExecutionResult(
            command_id=command_id,
            argv=argv,
            status="success",
            stdout=stdout_text,
            stderr=stderr_text,
            exit_code=0,
            duration_ms=round(elapsed, 2),
            truncated=truncated,
        )
