"""Run one independent manual Param 2 connection check."""

import logging
from time import perf_counter

from app.embeddings import EmbeddingError, EmbeddingErrorCategory
from app.param2 import configured_embedder

TEST_PHRASE = "A blue square."


def main() -> int:
    started = perf_counter()
    dimension = 0
    result = "fail"
    try:
        (vector,) = configured_embedder().embed([TEST_PHRASE], "query")
        dimension = len(vector)
        category = "none"
        result = "pass"
    except EmbeddingError as error:
        category = error.category.value
        if error.category is EmbeddingErrorCategory.MISSING_CONFIGURATION:
            result = "untested"
    except Exception:
        category = EmbeddingErrorCategory.INTERNAL_ERROR.value

    print(
        f"{result} elapsed_ms={(perf_counter() - started) * 1000:.1f} "
        f"dimension={dimension} category={category}"
    )
    return int(result != "pass")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    raise SystemExit(main())
