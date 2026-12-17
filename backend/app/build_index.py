"""CLI entrypoint for building LAABH local keyword and Param 2 search indexes."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from app.catalogue import CatalogueError
from app.embeddings import EmbeddingError
from app.indexing import (
    IndexError,
    Param2Limits,
    WorkloadEstimate,
    build_index,
)
from app.settings import load_settings


def _format_estimate_line(est: WorkloadEstimate) -> str:
    return (
        f"estimate data_mode={est.data_mode} search_mode={est.search_mode} "
        f"model={est.model} text_version={est.text_version} "
        f"fingerprint={est.data_fingerprint[:12]} "
        f"total_passages={est.total_passages} cached={est.cached_passages} "
        f"uncached={est.uncached_passages} unique_uncached={est.unique_uncached_texts} "
        f"chars={est.total_chars_to_embed} batch_size={est.max_batch_size} "
        f"planned_batches={est.planned_batches} estimated_requests={est.estimated_requests}"
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.build_index",
        description="Build or resume the LAABH search index using configured data and search modes.",
    )
    parser.add_argument(
        "--data-mode",
        choices=("sample", "real"),
        default=None,
        help="Override LAABH_DATA_MODE from backend/.env.",
    )
    parser.add_argument(
        "--search-mode",
        choices=("local", "param2"),
        default=None,
        help="Override LAABH_SEARCH_MODE from backend/.env.",
    )
    parser.add_argument(
        "--estimate-only",
        action="store_true",
        help="Estimate indexing workload without executing live embedding calls or committing.",
    )
    parser.add_argument(
        "--max-batch-size",
        type=int,
        default=None,
        help="Documented maximum batch size for Param 2 embedding requests (default: 1).",
    )
    parser.add_argument(
        "--max-chars-per-input",
        type=int,
        default=None,
        help="Documented maximum character length per input text for Param 2.",
    )
    parser.add_argument(
        "--max-requests-per-minute",
        type=int,
        default=None,
        help="Documented maximum requests per minute for Param 2.",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=None,
        help="Optional project root override.",
    )
    parser.add_argument(
        "--index-root",
        type=Path,
        default=None,
        help="Optional output root directory for generated indexes.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit final output as JSON.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    settings = load_settings()

    limits: Param2Limits | None = None
    if (
        args.max_batch_size is not None
        or args.max_chars_per_input is not None
        or args.max_requests_per_minute is not None
    ):
        try:
            limits = Param2Limits(
                max_batch_size=args.max_batch_size if args.max_batch_size is not None else 1,
                max_chars_per_input=args.max_chars_per_input,
                max_requests_per_minute=args.max_requests_per_minute,
            )
        except IndexError as exc:
            print(f"error category=invalid_limits detail={exc}", file=sys.stderr)
            return 1

    estimates: list[WorkloadEstimate] = []

    def _record_estimate(est: WorkloadEstimate) -> None:
        estimates.append(est)
        if not args.json:
            print(_format_estimate_line(est))

    try:
        result = build_index(
            settings=settings,
            data_mode=args.data_mode,
            search_mode=args.search_mode,
            limits=limits,
            project_root=args.project_root,
            index_root=args.index_root,
            estimate_only=args.estimate_only,
            on_estimate=_record_estimate,
        )
    except EmbeddingError as exc:
        retry = (
            f" retry_after_seconds={exc.retry_after_seconds}"
            if exc.retry_after_seconds is not None
            else ""
        )
        if args.json:
            print(
                json.dumps(
                    {
                        "status": "error",
                        "category": exc.category.value,
                        "retry_after_seconds": exc.retry_after_seconds,
                        "estimate": asdict(estimates[-1]) if estimates else None,
                    },
                    indent=2,
                )
            )
        else:
            print(f"fail category={exc.category.value}{retry}", file=sys.stderr)
        return 1
    except (IndexError, CatalogueError) as exc:
        if args.json:
            print(
                json.dumps(
                    {
                        "status": "error",
                        "category": "index_error",
                        "detail": str(exc),
                        "estimate": asdict(estimates[-1]) if estimates else None,
                    },
                    indent=2,
                )
            )
        else:
            print(f"fail category=index_error detail={exc}", file=sys.stderr)
        return 1

    if args.estimate_only or result.manifest is None:
        if args.json:
            print(
                json.dumps(
                    {
                        "status": "estimate_only",
                        "estimate": asdict(result.estimate),
                        "index_dir": str(result.index_dir),
                    },
                    indent=2,
                )
            )
        return 0

    manifest = result.manifest
    if args.json:
        print(
            json.dumps(
                {
                    "status": "ok",
                    "estimate": asdict(result.estimate),
                    "manifest": asdict(manifest),
                    "index_dir": str(result.index_dir),
                },
                indent=2,
            )
        )
    else:
        print(
            f"pass data_mode={manifest.data_mode} search_mode={manifest.search_mode} "
            f"label={manifest.label!r} model={manifest.model} "
            f"text_version={manifest.text_version} dimensions={manifest.dimensions} "
            f"passages={manifest.passage_count} schemes={manifest.scheme_count} "
            f"fingerprint={manifest.data_fingerprint[:12]}"
        )
    return 0


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    raise SystemExit(main())
