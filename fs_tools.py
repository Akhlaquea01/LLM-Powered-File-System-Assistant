"""
File tools for the resume assistant: read_file, list_files, write_file, search_in_file.

The tools never raise errors. If something fails they return
{"success": False, "error": "..."} so the LLM can read the problem.
"""

import os
from datetime import datetime

from docx import Document
from pypdf import PdfReader

# tools may only touch files inside the project folder
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SUPPORTED_TYPES = [".txt", ".pdf", ".docx"]


def _safe_path(path):
    full_path = os.path.abspath(os.path.join(BASE_DIR, path))
    try:
        inside = os.path.commonpath([BASE_DIR, full_path]) == BASE_DIR
    except ValueError:  # different drive on Windows
        inside = False
    if not inside:
        raise ValueError(f"Path '{path}' is outside the project folder")
    return full_path


def _format_time(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def _extract_text(full_path):
    ext = os.path.splitext(full_path)[1].lower()
    extra = {}

    if ext == ".txt":
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                text = f.read()
        except UnicodeDecodeError:
            with open(full_path, "r", encoding="latin-1") as f:
                text = f.read()

    elif ext == ".pdf":
        reader = PdfReader(full_path)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        extra["pages"] = len(reader.pages)

    elif ext == ".docx":
        doc = Document(full_path)
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                lines.append(" | ".join(cell.text.strip() for cell in row.cells))
        text = "\n".join(lines)

    else:
        raise ValueError(f"Unsupported file type '{ext}'. Supported: {', '.join(SUPPORTED_TYPES)}")

    return text, extra


def read_file(filepath: str) -> dict:
    """Read a PDF, TXT or DOCX file and return its text plus metadata."""
    try:
        full_path = _safe_path(filepath)

        if not os.path.exists(full_path):
            return {"success": False, "filepath": filepath, "error": "File not found"}
        if not os.path.isfile(full_path):
            return {"success": False, "filepath": filepath, "error": "That path is a folder, not a file"}

        text, extra = _extract_text(full_path)
        stats = os.stat(full_path)

        metadata = {
            "file_type": os.path.splitext(full_path)[1].lower(),
            "size_bytes": stats.st_size,
            "modified": _format_time(stats.st_mtime),
            "characters": len(text),
            "words": len(text.split()),
        }
        metadata.update(extra)

        if not text.strip():
            return {
                "success": False,
                "filepath": filepath,
                "error": "No text found in the file (maybe a scanned PDF?)",
                "metadata": metadata,
            }

        return {"success": True, "filepath": filepath, "content": text, "metadata": metadata}

    except Exception as e:
        return {"success": False, "filepath": filepath, "error": f"{type(e).__name__}: {e}"}


def list_files(directory: str, extension: str = None) -> list:
    """List files in a folder as [{name, size_bytes, modified}]. On error: [{"error": ...}]."""
    try:
        full_dir = _safe_path(directory)

        if not os.path.isdir(full_dir):
            return [{"error": f"Directory '{directory}' not found"}]

        if extension:
            extension = extension.lower()
            if not extension.startswith("."):
                extension = "." + extension

        results = []
        for name in sorted(os.listdir(full_dir)):
            path = os.path.join(full_dir, name)
            if not os.path.isfile(path):
                continue
            if extension and os.path.splitext(name)[1].lower() != extension:
                continue

            stats = os.stat(path)
            results.append({
                "name": name,
                "size_bytes": stats.st_size,
                "modified": _format_time(stats.st_mtime),
            })
        return results

    except Exception as e:
        return [{"error": f"{type(e).__name__}: {e}"}]


def write_file(filepath: str, content: str) -> dict:
    """Write text to a file, creating folders if needed."""
    try:
        full_path = _safe_path(filepath)

        # stop the LLM from overwriting a real resume
        if os.path.splitext(full_path)[1].lower() in (".pdf", ".docx"):
            return {
                "success": False,
                "filepath": filepath,
                "error": "write_file only writes plain text. Use a .txt or .md filename.",
            }

        existed = os.path.exists(full_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)

        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)

        return {
            "success": True,
            "filepath": filepath,
            "bytes_written": len(content.encode("utf-8")),
            "overwritten": existed,
        }

    except Exception as e:
        return {"success": False, "filepath": filepath, "error": f"{type(e).__name__}: {e}"}


def search_in_file(filepath: str, keyword: str, context_lines: int = 1) -> dict:
    """Case-insensitive keyword search. Each match includes the lines around it."""
    if not keyword or not keyword.strip():
        return {"success": False, "filepath": filepath, "error": "Keyword is empty"}

    file_data = read_file(filepath)
    if not file_data["success"]:
        return file_data

    lines = file_data["content"].splitlines()
    needle = keyword.lower()

    matches = []
    for i, line in enumerate(lines):
        if needle in line.lower():
            start = max(0, i - context_lines)
            end = min(len(lines), i + context_lines + 1)
            matches.append({
                "line_number": i + 1,
                "line": line.strip(),
                "context": "\n".join(lines[start:end]),
            })

    return {
        "success": True,
        "filepath": filepath,
        "keyword": keyword,
        "match_count": len(matches),
        "matches": matches,
    }


if __name__ == "__main__":
    print(list_files("resumes"))
