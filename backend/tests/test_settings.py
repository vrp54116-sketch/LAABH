from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app import check_config, settings as settings_module
from app.main import app
from app.settings import DEFAULT_ENV_FILE, load_settings


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_default_env_file_is_absolute_and_cwd_independent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = Path(settings_module.__file__).resolve().parent.parent / ".env"
    assert DEFAULT_ENV_FILE.is_absolute()
    assert DEFAULT_ENV_FILE == expected

    dir_a = tmp_path / "cwd_a"
    dir_b = tmp_path / "nested" / "cwd_b"
    dir_a.mkdir(parents=True)
    dir_b.mkdir(parents=True)

    monkeypatch.chdir(dir_a)
    env_file = tmp_path / ".env"
    monkeypatch.setenv("LAABH_ENV_FILE", str(env_file))
    settings_a = load_settings(environ={})

    monkeypatch.chdir(dir_b)
    settings_b = load_settings(environ={})

    assert settings_a.env_file == env_file
    assert settings_b.env_file == env_file


def test_missing_configuration_allows_local_development(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing_env_file = tmp_path / "absent.env"
    settings = load_settings(env_file=missing_env_file, environ={})

    assert settings.bharatgen_api_key is None
    assert settings.bharatgen_embedding_url is None
    assert settings.bharatgen_model_id is None
    assert settings.laabh_data_mode == "sample"
    assert settings.laabh_search_mode == "local"
    assert settings.missing_fields == [
        "BHARATGEN_API_KEY",
        "BHARATGEN_EMBEDDING_URL",
        "BHARATGEN_MODEL_ID",
    ]

    exit_code = check_config.main(env_file=missing_env_file, environ={})
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""

    report = json.loads(captured.out)
    assert set(report.keys()) == {"flags", "modes", "missing_fields"}
    assert report["flags"] == {
        "env_file_present": False,
        "bharatgen_api_key_set": False,
        "bharatgen_embedding_url_set": False,
        "bharatgen_model_id_set": False,
        "bharatgen_configured": False,
        "local_development_ready": True,
    }
    assert report["modes"] == {
        "data_mode": "sample",
        "search_mode": "local",
    }
    assert report["missing_fields"] == [
        "BHARATGEN_API_KEY",
        "BHARATGEN_EMBEDDING_URL",
        "BHARATGEN_MODEL_ID",
    ]


def test_process_environment_takes_precedence_over_dotenv(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "BHARATGEN_API_KEY=dotenv-disposable-placeholder",
                "BHARATGEN_EMBEDDING_URL=https://dotenv.example.invalid/embed",
                "BHARATGEN_MODEL_ID=dotenv-model",
                "LAABH_DATA_MODE=sample",
                "LAABH_SEARCH_MODE=local",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    process_env = {
        "BHARATGEN_API_KEY": "process-disposable-placeholder",
        "LAABH_DATA_MODE": "imported",
    }
    settings = load_settings(env_file=env_file, environ=process_env)

    assert isinstance(settings.bharatgen_api_key, SecretStr)
    assert settings.bharatgen_api_key.get_secret_value() == "process-disposable-placeholder"
    assert settings.bharatgen_embedding_url == "https://dotenv.example.invalid/embed"
    assert settings.bharatgen_model_id == "dotenv-model"
    assert settings.laabh_data_mode == "imported"
    assert settings.laabh_search_mode == "local"
    assert settings.missing_fields == []


def test_process_empty_env_var_overrides_dotenv_value(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BHARATGEN_API_KEY=dotenv-disposable-placeholder\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file=env_file, environ={"BHARATGEN_API_KEY": ""})
    assert settings.bharatgen_api_key is None
    assert "BHARATGEN_API_KEY" in settings.missing_fields


def test_dummy_secret_never_appears_in_output_or_representations(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dummy_secret = "disposable-dummy-token-xyz-987654"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"BHARATGEN_API_KEY={dummy_secret}",
                "BHARATGEN_EMBEDDING_URL=https://example.invalid/v1/embeddings",
                "BHARATGEN_MODEL_ID=param-2-test-placeholder",
                "LAABH_DATA_MODE=sample",
                "LAABH_SEARCH_MODE=local",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file=env_file, environ={})
    assert isinstance(settings.bharatgen_api_key, SecretStr)
    assert dummy_secret not in str(settings)
    assert dummy_secret not in repr(settings)
    assert dummy_secret not in str(settings.bharatgen_api_key)
    assert dummy_secret not in repr(settings.bharatgen_api_key)
    assert dummy_secret not in settings.model_dump_json()

    exit_code = check_config.main(env_file=env_file, environ={})
    captured = capsys.readouterr()
    assert exit_code == 0
    assert dummy_secret not in captured.out
    assert dummy_secret not in captured.err
    assert "https://example.invalid" not in captured.out
    assert "param-2-test-placeholder" not in captured.out

    report = json.loads(captured.out)
    assert report["flags"]["bharatgen_api_key_set"] is True
    assert report["flags"]["bharatgen_embedding_url_set"] is True
    assert report["flags"]["bharatgen_model_id_set"] is True
    assert report["flags"]["bharatgen_configured"] is True
    assert report["missing_fields"] == []


def test_cli_check_config_with_disposable_process_env(tmp_path: Path) -> None:
    backend_dir = Path(settings_module.__file__).resolve().parent.parent
    dummy_secret = "disposable-cli-dummy-token-42"
    disposable_env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("BHARATGEN_", "LAABH_"))
    }
    disposable_env["LAABH_ENV_FILE"] = str(tmp_path / ".env")
    disposable_env["BHARATGEN_API_KEY"] = dummy_secret

    result = subprocess.run(
        [sys.executable, "-m", "app.check_config"],
        cwd=backend_dir,
        env=disposable_env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stderr == ""
    assert dummy_secret not in result.stdout
    report = json.loads(result.stdout)
    assert report["flags"]["bharatgen_api_key_set"] is True
    assert report["flags"]["local_development_ready"] is True
    assert "BHARATGEN_API_KEY" not in report["missing_fields"]


def test_fastapi_startup_from_two_cwds_selects_same_env_file(tmp_path: Path) -> None:
    backend_dir = Path(settings_module.__file__).resolve().parent.parent
    cwd_one = tmp_path / "start_one"
    cwd_two = tmp_path / "start_two"
    cwd_one.mkdir()
    cwd_two.mkdir()

    probe = (
        "import asyncio, json\n"
        "from app.main import app\n"
        "async def run():\n"
        "    async with app.router.lifespan_context(app):\n"
        "        print(json.dumps({'env_file': str(app.state.settings.env_file)}))\n"
        "asyncio.run(run())\n"
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("BHARATGEN_", "LAABH_"))
    }
    env["LAABH_ENV_FILE"] = str(tmp_path / ".env")
    env["PYTHONPATH"] = str(backend_dir)

    res_one = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=cwd_one,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    res_two = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=cwd_two,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_one.returncode == 0, res_one.stderr
    assert res_two.returncode == 0, res_two.stderr

    path_one = json.loads(res_one.stdout)["env_file"]
    path_two = json.loads(res_two.stdout)["env_file"]
    expected = str(tmp_path / ".env")
    assert path_one == expected
    assert path_two == expected


@pytest.mark.anyio
async def test_routes_do_not_expose_secrets_or_settings() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        home_resp = await client.get("/")
        health_resp = await client.get("/health")

    assert home_resp.status_code == 200
    assert home_resp.json() == {"name": "LAABH"}
    assert health_resp.status_code == 200
    assert health_resp.json() == {"status": "ok"}
