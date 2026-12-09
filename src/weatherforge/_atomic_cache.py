"""! @brief Publish cache entries atomically."""

from pathlib import Path
from tempfile import NamedTemporaryFile


def write_atomic(path: Path, data: bytes) -> None:
    """! @brief Publish a cache file by replacing it with a complete sibling temporary file.

    @param path Destination path. Missing parent directories are created.
    @param data Complete payload to publish.
    @exception OSError If creating, writing, or replacing the file fails.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
