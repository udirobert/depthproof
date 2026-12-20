"""Input loading and validation orchestration."""

from pathlib import Path

from .parser import parse_las_bytes
from .validate import validate_document


class InputFailure(Exception):
    pass


def load_document(
    path_text,
    max_bytes=64 * 1024 * 1024,
    max_rows=100000,
    max_lines=1000000,
    max_values=2000000,
    stdin_buffer=None,
):
    source = path_text
    if path_text == "-":
        if stdin_buffer is None:
            raise InputFailure("stdin is not available")
        data = stdin_buffer.read(max_bytes + 1)
    else:
        path = Path(path_text)
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise InputFailure(f"cannot stat input: {exc}") from exc
        if size > max_bytes:
            raise InputFailure(
                f"input is {size} bytes, above the {max_bytes}-byte safety limit"
            )
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise InputFailure(f"cannot read input: {exc}") from exc
    if len(data) > max_bytes:
        raise InputFailure(f"input is larger than the {max_bytes}-byte safety limit")
    doc = parse_las_bytes(
        data,
        source=source,
        max_rows=max_rows,
        max_lines=max_lines,
        max_values=max_values,
    )
    return validate_document(doc)
