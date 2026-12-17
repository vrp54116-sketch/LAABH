from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, SecretStr, field_validator

BACKEND_DIR: Path = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE: Path = BACKEND_DIR / ".env"

_DOUBLE_QUOTE_ESCAPE_RE = re.compile(r'\\([\\"nrt])')
_DOUBLE_QUOTE_ESCAPES: dict[str, str] = {
    "\\": "\\",
    '"': '"',
    "n": "\n",
    "r": "\r",
    "t": "\t",
}


def _strip_unquoted_comment(value: str) -> str:
    """Strip an inline `#` comment preceded by whitespace from an unquoted value."""
    for idx, ch in enumerate(value):
        if ch == "#" and idx > 0 and value[idx - 1].isspace():
            return value[:idx].rstrip()
    return value.strip()


def _parse_dotenv_value(raw_value: str) -> str:
    """Parse a single `.env` value supporting single/double quotes and unquoted text."""
    value = raw_value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        inner = value[1:-1]
        if value[0] == '"':
            return _DOUBLE_QUOTE_ESCAPE_RE.sub(
                lambda match: _DOUBLE_QUOTE_ESCAPES[match.group(1)],
                inner,
            )
        return inner
    return _strip_unquoted_comment(value)


def parse_dotenv_file(env_file: Path) -> dict[str, str]:
    """Read key-value pairs from a `.env` file without mutating `os.environ`."""
    if not env_file.is_file():
        return {}

    parsed: dict[str, str] = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[len("export ") :].lstrip()
        if "=" not in stripped:
            continue
        key, raw_value = stripped.split("=", 1)
        key = key.strip()
        if not key:
            continue
        parsed[key] = _parse_dotenv_value(raw_value)
    return parsed


def _normalize_optional_str(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, SecretStr):
        raw = value.get_secret_value().strip()
        return raw if raw else None
    if isinstance(value, str):
        raw = value.strip()
        return raw if raw else None
    return str(value)


class Settings(BaseModel):
    """Server-side application settings loaded from `backend/.env` and process env."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    env_file: Path = DEFAULT_ENV_FILE
    bharatgen_api_key: SecretStr | None = None
    bharatgen_embedding_url: str | None = None
    bharatgen_model_id: str | None = None
    laabh_data_mode: str = "sample"
    laabh_search_mode: str = "local"

    @field_validator("bharatgen_api_key", mode="before")
    @classmethod
    def _validate_api_key(cls, value: object) -> SecretStr | None:
        if value is None:
            return None
        if isinstance(value, SecretStr):
            return value if value.get_secret_value().strip() else None
        if isinstance(value, str):
            stripped = value.strip()
            return SecretStr(stripped) if stripped else None
        raise TypeError("BHARATGEN_API_KEY must be a string or SecretStr")

    @field_validator("bharatgen_embedding_url", "bharatgen_model_id", mode="before")
    @classmethod
    def _validate_optional_str(cls, value: object) -> str | None:
        return _normalize_optional_str(value)

    @field_validator("laabh_data_mode", mode="before")
    @classmethod
    def _validate_data_mode(cls, value: object) -> str:
        normalized = _normalize_optional_str(value)
        return normalized if normalized is not None else "sample"

    @field_validator("laabh_search_mode", mode="before")
    @classmethod
    def _validate_search_mode(cls, value: object) -> str:
        normalized = _normalize_optional_str(value)
        return normalized if normalized is not None else "local"

    @property
    def has_bharatgen_api_key(self) -> bool:
        return self.bharatgen_api_key is not None and bool(
            self.bharatgen_api_key.get_secret_value().strip()
        )

    @property
    def has_bharatgen_embedding_url(self) -> bool:
        return bool(self.bharatgen_embedding_url)

    @property
    def has_bharatgen_model_id(self) -> bool:
        return bool(self.bharatgen_model_id)

    @property
    def is_bharatgen_configured(self) -> bool:
        return (
            self.has_bharatgen_api_key
            and self.has_bharatgen_embedding_url
            and self.has_bharatgen_model_id
        )

    @property
    def missing_fields(self) -> list[str]:
        missing: list[str] = []
        if not self.has_bharatgen_api_key:
            missing.append("BHARATGEN_API_KEY")
        if not self.has_bharatgen_embedding_url:
            missing.append("BHARATGEN_EMBEDDING_URL")
        if not self.has_bharatgen_model_id:
            missing.append("BHARATGEN_MODEL_ID")
        return missing

    def config_report(self) -> dict[str, Any]:
        """Return safe configuration status with flags, modes, and missing field names only."""
        return {
            "flags": {
                "env_file_present": self.env_file.is_file(),
                "bharatgen_api_key_set": self.has_bharatgen_api_key,
                "bharatgen_embedding_url_set": self.has_bharatgen_embedding_url,
                "bharatgen_model_id_set": self.has_bharatgen_model_id,
                "bharatgen_configured": self.is_bharatgen_configured,
                "local_development_ready": True,
            },
            "modes": {
                "data_mode": self.laabh_data_mode,
                "search_mode": self.laabh_search_mode,
            },
            "missing_fields": self.missing_fields,
        }


def load_settings(
    env_file: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Load settings from `backend/.env` with real process environment precedence."""
    configured_file = os.environ.get("LAABH_ENV_FILE")
    default_file = Path(configured_file) if configured_file else DEFAULT_ENV_FILE
    resolved_env_file = (env_file if env_file is not None else default_file).resolve()
    dotenv_values = parse_dotenv_file(resolved_env_file)
    process_env = os.environ if environ is None else environ
    merged: dict[str, str] = {**dotenv_values, **process_env}

    return Settings(
        env_file=resolved_env_file,
        bharatgen_api_key=merged.get("BHARATGEN_API_KEY"),
        bharatgen_embedding_url=merged.get("BHARATGEN_EMBEDDING_URL"),
        bharatgen_model_id=merged.get("BHARATGEN_MODEL_ID"),
        laabh_data_mode=merged.get("LAABH_DATA_MODE", "sample"),
        laabh_search_mode=merged.get("LAABH_SEARCH_MODE", "local"),
    )


def get_settings() -> Settings:
    """Return freshly loaded settings bound to the module-derived `backend/.env` path."""
    return load_settings()
