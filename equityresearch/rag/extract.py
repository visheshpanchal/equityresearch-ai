"""Document extraction (PDF/DOCX/HTML/XML -> markdown) via ragrock."""

from pathlib import Path
from typing import Any

from ragrock import DocumentExtractor


def extract_documents(path: Path, recursive: bool = True) -> list[Any]:
    """Extracts one file or every supported file in a directory.

    Args:
        path: File or directory.
        recursive: Walk subdirectories when `path` is a directory.

    Returns:
        ragrock `Document` objects (`.markdown`, `.elements`, `.metadata`).
    """
    extractor = DocumentExtractor()
    if path.is_dir():
        return list(extractor.extract_directory(path, recursive=recursive))
    return [extractor.extract(path)]
