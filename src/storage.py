
import os

from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable, TextIO


def atomic_write(
    output: Path,
    serializer: Callable[[TextIO], None]
) -> None:

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    temp_path = None

    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=output.parent,
            suffix=".tmp",
            delete=False
        ) as file:

            temp_path = Path(file.name)

            serializer(file)

            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, output)

    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
