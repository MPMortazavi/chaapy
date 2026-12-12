"""Files to upload with ``sendPhoto`` / ``sendDocument`` (multipart only)."""
from __future__ import annotations

import io
import mimetypes
import os
from pathlib import Path
from typing import BinaryIO, Optional, Tuple, Union


class InputFile:
    """Base class: something that can be read into ``(filename, bytes, mime)``."""

    filename: str

    def read(self) -> bytes:  # pragma: no cover - abstract
        raise NotImplementedError

    def as_tuple(self) -> Tuple[str, bytes, str]:
        data = self.read()
        mime = mimetypes.guess_type(self.filename)[0] or "application/octet-stream"
        return self.filename, data, mime


class FSInputFile(InputFile):
    """A file on disk."""

    def __init__(self, path: Union[str, "os.PathLike[str]"], filename: Optional[str] = None) -> None:
        self.path = Path(path)
        self.filename = filename or self.path.name

    def read(self) -> bytes:
        return self.path.read_bytes()


class BufferedInputFile(InputFile):
    """Raw bytes already in memory."""

    def __init__(self, data: bytes, filename: str) -> None:
        self.data = data
        self.filename = filename

    def read(self) -> bytes:
        return self.data


class StreamInputFile(InputFile):
    """An open binary file-like object (it is read completely)."""

    def __init__(self, stream: BinaryIO, filename: Optional[str] = None) -> None:
        self.stream = stream
        name = filename or getattr(stream, "name", None) or "file"
        self.filename = os.path.basename(str(name))

    def read(self) -> bytes:
        return self.stream.read()


def to_input_file(value: Union[InputFile, str, "os.PathLike[str]", bytes, BinaryIO], default_name: str) -> InputFile:
    """Accepts an :class:`InputFile`, a path, raw bytes or a binary stream."""
    if isinstance(value, InputFile):
        return value
    if isinstance(value, (bytes, bytearray)):
        return BufferedInputFile(bytes(value), default_name)
    if isinstance(value, (str, os.PathLike)):
        text = str(value)
        if text.startswith(("http://", "https://")):
            raise ValueError("Chaapar does not support sending files by URL; upload the file content instead")
        return FSInputFile(value)
    if isinstance(value, io.IOBase) or hasattr(value, "read"):
        return StreamInputFile(value)  # type: ignore[arg-type]
    raise TypeError(f"Unsupported file value: {type(value).__name__}")


__all__ = ["InputFile", "FSInputFile", "BufferedInputFile", "StreamInputFile", "to_input_file"]
