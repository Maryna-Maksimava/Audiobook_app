"""Blob storage behind one interface (D19). Now: a directory (Docker volume). Keys are relative paths."""
import os
import pathlib
import shutil
from typing import BinaryIO


def default() -> "Storage":
    """The storage of this process, from BLOB_DIR."""
    global _default
    if _default is None:
        _default = Storage(os.environ["BLOB_DIR"])
    return _default


_default = None


class TooLarge(Exception):
    pass


class Storage:
    def __init__(self, root: str):
        self.root = pathlib.Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> pathlib.Path:
        p = (self.root / key).resolve()
        if not p.is_relative_to(self.root.resolve()):
            raise ValueError(f"bad key {key!r}")
        return p

    def put(self, key: str, src: BinaryIO, max_bytes: int | None = None) -> int:
        """Write atomically (tmp + rename). Returns size. Nothing is left behind on failure."""
        dst = self.path(key)
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + ".part")
        n = 0
        try:
            with open(tmp, "wb") as f:
                while buf := src.read(1 << 20):
                    n += len(buf)
                    if max_bytes is not None and n > max_bytes:
                        raise TooLarge(key)
                    f.write(buf)
            os.replace(tmp, dst)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        return n

    def open(self, key: str) -> BinaryIO:
        return open(self.path(key), "rb")

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> None:
        shutil.rmtree(self.path(prefix), ignore_errors=True)
