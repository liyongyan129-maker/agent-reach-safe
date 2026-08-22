# -*- coding: utf-8 -*-
"""Configuration storage for open_web_intel.

Settings live in ``~/.open-web-intel/config.yaml``. Reading never creates files or
directories; the private directory is created lazily on the first write. The
file and its directory are owner-only (0o600 / 0o700) and every symlink in the
path is rejected so a hostile link can never redirect a credential read/write.
"""

import os
import stat
import tempfile
from pathlib import Path
from typing import Any, Optional

import yaml

from open_web_intel.utils.paths import (
    PrivatePathError,
    ensure_no_symlink_path,
    home_dir,
    make_private_dir,
    read_small_text_no_follow,
)

_MAX_CONFIG_BYTES = 1024 * 1024

#: Keys that must never be printed or serialised in full.
_SENSITIVE_MARKERS = (
    "key",
    "token",
    "password",
    "proxy",
    "cookie",
    "secret",
    "session",
    "sessdata",
    "csrf",
    "auth",
    "cred",
    "ct0",
)


class ConfigError(RuntimeError):
    """Base class for configuration errors safe to show to a user."""


class ConfigReadOnlyError(ConfigError):
    """Raised when a read-only config is asked to mutate."""


class ConfigSecurityError(ConfigError):
    """Raised when a config path could redirect a credential read or write."""


def _reject_symlink(path: Path, label: str) -> None:
    try:
        ensure_no_symlink_path(path, label)
    except PrivatePathError as exc:
        raise ConfigSecurityError(str(exc)) from exc


def _atomic_write_yaml(target: Path, data: dict) -> None:
    """Atomically replace *target* with owner-only YAML.

    The temp file is created beside the target so ``os.replace`` stays an atomic
    same-filesystem rename. A symlink appearing in place of the target is
    rejected rather than followed or silently replaced.
    """
    _reject_symlink(target, "配置文件")
    fd, tmp_name = tempfile.mkstemp(
        dir=str(target.parent),
        prefix=f".{target.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        if os.name != "nt" and hasattr(os, "fchmod"):
            os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            yaml.safe_dump(data, handle, default_flow_style=False, allow_unicode=True)
            handle.flush()
            os.fsync(handle.fileno())

        # Fail closed if a link appeared while serialising. A later race is
        # still safe: os.replace swaps the directory entry, it never follows a
        # symlink into its target.
        _reject_symlink(target, "配置文件")
        os.replace(tmp_path, target)
        if os.name != "nt":
            os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)

        if os.name != "nt" and hasattr(os, "O_DIRECTORY"):
            try:
                dir_fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                pass
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


class Config:
    """Manage open_web_intel configuration."""

    CONFIG_DIR = home_dir() / ".open-web-intel"
    CONFIG_FILE = CONFIG_DIR / "config.yaml"

    #: Feature name -> config keys required for it to count as configured.
    FEATURE_REQUIREMENTS = {
        "github_token": ["github_token"],
    }

    def __init__(
        self,
        config_path: Optional[Path] = None,
        *,
        read_only: bool = False,
    ):
        self.config_path = Path(config_path) if config_path else self.CONFIG_FILE
        self.config_dir = self.config_path.parent
        self.read_only = read_only
        self.data: dict = {}
        self.load()

    def _ensure_dir(self):
        _reject_symlink(self.config_dir, "配置目录")
        make_private_dir(self.config_dir)
        _reject_symlink(self.config_dir, "配置目录")

    def load(self):
        """Load config from YAML, failing closed on any unsafe path."""
        _reject_symlink(self.config_dir, "配置目录")
        _reject_symlink(self.config_path, "配置文件")
        try:
            payload = read_small_text_no_follow(
                self.config_path,
                max_bytes=_MAX_CONFIG_BYTES,
            )
        except PrivatePathError as exc:
            raise ConfigSecurityError(str(exc)) from exc
        if payload is None:
            self.data = {}
            return

        loaded = yaml.safe_load(payload) or {}
        if not isinstance(loaded, dict):
            raise ConfigError("配置文件顶层必须是对象")
        self.data = loaded

    def save(self):
        """Persist atomically, refusing to mutate a read-only config."""
        if self.read_only:
            raise ConfigReadOnlyError("当前配置是只读的，不能保存")
        self._ensure_dir()
        _atomic_write_yaml(self.config_path, self.data)

    def get(self, key: str, default: Any = None) -> Any:
        """Read a value: config file first, then an uppercase env var."""
        if key in self.data:
            return self.data[key]
        env_val = os.environ.get(key.upper())
        if env_val:
            return env_val
        return default

    def set(self, key: str, value: Any):
        """Set a value and persist, rolling back in-memory state on failure."""
        if self.read_only:
            raise ConfigReadOnlyError("当前配置是只读的，不能修改")
        missing = object()
        previous = self.data.get(key, missing)
        self.data[key] = value
        try:
            self.save()
        except BaseException:
            if previous is missing:
                self.data.pop(key, None)
            else:
                self.data[key] = previous
            raise

    def delete(self, key: str):
        """Delete a key and persist, restoring it if the write fails."""
        if self.read_only:
            raise ConfigReadOnlyError("当前配置是只读的，不能修改")
        missing = object()
        previous = self.data.pop(key, missing)
        try:
            self.save()
        except BaseException:
            if previous is not missing:
                self.data[key] = previous
            raise

    def is_configured(self, feature: str) -> bool:
        """Return True when every required key for *feature* is present."""
        required = self.FEATURE_REQUIREMENTS.get(feature, [])
        return all(self.get(key) for key in required)

    def get_configured_features(self) -> dict:
        """Return ``{feature: bool}`` for every known feature."""
        return {
            feature: self.is_configured(feature)
            for feature in self.FEATURE_REQUIREMENTS
        }

    def to_dict(self) -> dict:
        """Return config as a dict with sensitive values masked."""
        masked = {}
        for key, value in self.data.items():
            if any(marker in key.lower() for marker in _SENSITIVE_MARKERS):
                masked[key] = "[REDACTED]" if value else None
            else:
                masked[key] = value
        return masked
