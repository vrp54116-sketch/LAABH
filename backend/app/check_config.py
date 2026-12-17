from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from app.settings import load_settings


def main(
    env_file: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Print safe configuration flags, modes, and missing field names; allow missing key."""
    settings = load_settings(env_file=env_file, environ=environ)
    print(json.dumps(settings.config_report(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
