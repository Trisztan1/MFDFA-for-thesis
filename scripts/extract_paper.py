#!/usr/bin/env python3
"""Extract a paper's full text into docs/papers/text/<id>.md (tier 2).

Also supports --check to grade an existing text file (for example markdown
returned by an MCP) with the same quality metrics.

Exit codes:
   0  good or partial quality (file written / check passed)
  10  usage error
  20  no PDF extraction backend installed
  21  PDF or input file is missing
  22  extraction failed
  23  poor quality (file written, but must not be accepted silently)
  24  file is not a PDF
  25  filesystem error
"""

import argparse
import json
import os
import re
import sys
import tempfile

DEFAULT_PDF_DIR = os.path.join("docs", "papers", "raw")
DEFAULT_TEXT_DIR = os.path.join("docs", "papers", "text")
PDF_MAGIC = b"%PDF-"
GARBLED_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]")
PAGE_MARKER_RE = re.compile(r"<!--\s*page\s+\d+\s*-->")
HEADINGS = [
    "abstract",
    "introduction",
    "background",
    "related work",
    "methods",
    "materials and methods",
    "methodology",
    "experimental",
    "experiments",
    "results",
    "discussion",
    "conclusion",
    "conclusions",
    "references",
    "acknowledgements",
    "acknowledgments",
]


class NoBackend(Exception):
    pass


class ExtractionFailed(Exception):
    pass


def emit(payload, code):
    print(json.dumps(payload, ensure_ascii=False))
    sys.exit(code)


def atomic_write(path, text):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".extract-", suffix=".part", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def extract_pages(pdf_path):
    attempts = []
    tried = False
    try:
        import pypdf  # type: ignore

        tried = True
        try:
            reader = pypdf.PdfReader(pdf_path)
            pages = [(page.extract_text() or "") for page in reader.pages]
            return pages, "pypdf", str(getattr(pypdf, "__version__", "unknown"))
        except Exception as exc:
            attempts.append("pypdf: %s" % exc)
    except ImportError:
        pass
    try:
        from pdfminer.high_level import extract_pages as pdfminer_extract_pages  # type: ignore
        from pdfminer.layout import LTTextContainer  # type: ignore
        import pdfminer  # type: ignore

        tried = True
        try:
            pages = []
            for layout in pdfminer_extract_pages(pdf_path):
                pages.append(
                    "".join(
                        element.get_text()
                        for element in layout
                        if isinstance(element, LTTextContainer)
                    )
                )
            return pages, "pdfminer.six", str(
                getattr(pdfminer, "__version__", "unknown")
            )
        except Exception as exc:
            attempts.append("pdfminer.six: %s" % exc)
    except ImportError:
        pass
    if not tried:
        raise NoBackend("install pypdf or pdfminer.six")
    raise ExtractionFailed("; ".join(attempts) or "no text extracted")


def measure(text, page_count):
    char_count = len(text)
    chars_per_page = round(char_count / page_count, 1) if page_count else None
    garbled = len(GARBLED_RE.findall(text))
    garbled_ratio = round(garbled / char_count, 6) if char_count else 0.0
    lowered = text.lower()
    headings = sorted({word for word in HEADINGS if word in lowered})
    if char_count < 500 or garbled_ratio > 0.02:
        quality = "poor"
    elif chars_per_page is None:
        if char_count >= 8000 and garbled_ratio <= 0.005 and len(headings) >= 2:
            quality = "good"
        elif char_count < 1000:
            quality = "poor"
        else:
            quality = "partial"
    elif chars_per_page < 200:
        quality = "poor"
    elif chars_per_page >= 800 and garbled_ratio <= 0.005 and len(headings) >= 2:
        quality = "good"
    else:
        quality = "partial"
    return {
        "quality": quality,
        "char_count": char_count,
        "page_count": page_count,
        "chars_per_page": chars_per_page,
        "garbled_ratio": garbled_ratio,
        "headings": headings,
    }


def probe():
    available = []
    try:
        import pypdf  # type: ignore

        available.append(
            {"extractor": "pypdf", "version": str(getattr(pypdf, "__version__", "unknown"))}
        )
    except ImportError:
        pass
    try:
        import pdfminer  # type: ignore

        available.append(
            {
                "extractor": "pdfminer.six",
                "version": str(getattr(pdfminer, "__version__", "unknown")),
            }
        )
    except ImportError:
        pass
    python_version = ".".join(str(part) for part in sys.version_info[:3])
    if available:
        emit(
            {
                "status": "ok",
                "python": python_version,
                "extractor": available[0]["extractor"],
                "extractor_version": available[0]["version"],
                "available": available,
            },
            0,
        )
    emit(
        {
            "status": "unavailable",
            "python": python_version,
            "error": "no PDF extraction backend installed",
            "install": "python -m pip install pypdf",
            "checked": ["pypdf", "pdfminer.six"],
        },
        20,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Extract, import, or grade paper text."
    )
    parser.add_argument("--id", help="paper id (default file names)")
    parser.add_argument(
        "--pdf", help="input PDF path (default docs/papers/raw/<id>.pdf)"
    )
    parser.add_argument(
        "--out", help="output path (default docs/papers/text/<id>.md)"
    )
    parser.add_argument(
        "--check",
        metavar="TEXT",
        help="grade an existing text file instead of extracting",
    )
    parser.add_argument(
        "--import",
        dest="import_path",
        metavar="TEXT",
        help="copy text from an MCP storage file into docs/papers/text/",
    )
    parser.add_argument("--pages", type=int, help="page count override for --check")
    parser.add_argument(
        "--probe",
        action="store_true",
        help="check Python and the extraction backend, then exit",
    )
    args = parser.parse_args()

    if args.probe:
        probe()

    if args.import_path:
        if not args.id:
            emit({"status": "error", "error": "--id is required with --import"}, 10)
        try:
            with open(
                args.import_path, "r", encoding="utf-8", errors="replace"
            ) as handle:
                raw = handle.read()
        except OSError as exc:
            emit(
                {"status": "missing", "path": args.import_path, "error": str(exc)},
                21,
            )
        out_path = args.out or os.path.join(DEFAULT_TEXT_DIR, args.id + ".md")
        rendered = raw if raw.endswith("\n") else raw + "\n"
        try:
            atomic_write(out_path, rendered)
        except OSError as exc:
            emit({"status": "io_error", "error": str(exc)}, 25)
        markers = PAGE_MARKER_RE.findall(raw)
        pages = args.pages or (len(markers) or None)
        text = PAGE_MARKER_RE.sub("", raw)
        metrics = measure(text, pages)
        payload = {
            "status": "ok" if metrics["quality"] != "poor" else "poor_quality",
            "id": args.id,
            "out": out_path,
            "extractor": "arxiv-mcp-server",
            "extractor_version": None,
            "extraction_source": "mcp_markdown",
        }
        payload.update(metrics)
        emit(payload, 0 if metrics["quality"] != "poor" else 23)

    if args.check:
        try:
            with open(args.check, "r", encoding="utf-8", errors="replace") as handle:
                raw = handle.read()
        except OSError as exc:
            emit({"status": "missing", "error": str(exc)}, 21)
        markers = PAGE_MARKER_RE.findall(raw)
        pages = args.pages or (len(markers) or None)
        text = PAGE_MARKER_RE.sub("", raw)
        metrics = measure(text, pages)
        payload = {
            "status": "ok" if metrics["quality"] != "poor" else "poor_quality",
            "path": args.check,
        }
        payload.update(metrics)
        emit(payload, 0 if metrics["quality"] != "poor" else 23)

    if not args.id:
        emit({"status": "error", "error": "--id is required unless --check is used"}, 10)
    pdf_path = args.pdf or os.path.join(DEFAULT_PDF_DIR, args.id + ".pdf")
    out_path = args.out or os.path.join(DEFAULT_TEXT_DIR, args.id + ".md")
    if not os.path.isfile(pdf_path):
        emit({"status": "missing", "id": args.id, "path": pdf_path}, 21)
    try:
        with open(pdf_path, "rb") as handle:
            head = handle.read(len(PDF_MAGIC))
    except OSError as exc:
        emit({"status": "io_error", "error": str(exc)}, 25)
    if not head.startswith(PDF_MAGIC):
        emit({"status": "not_pdf", "id": args.id, "path": pdf_path}, 24)
    try:
        pages_text, extractor, version = extract_pages(pdf_path)
    except NoBackend as exc:
        emit({"status": "unavailable", "id": args.id, "error": str(exc)}, 20)
    except ExtractionFailed as exc:
        emit({"status": "failed", "id": args.id, "error": str(exc)}, 22)
    content = "\n\n".join(page.strip() for page in pages_text).strip()
    rendered = (
        "\n\n".join(
            "<!-- page %d -->\n%s" % (index + 1, page.strip())
            for index, page in enumerate(pages_text)
        ).strip()
        + "\n"
    )
    try:
        atomic_write(out_path, rendered)
    except OSError as exc:
        emit({"status": "io_error", "error": str(exc)}, 25)
    metrics = measure(content, len(pages_text) or None)
    payload = {
        "status": "ok" if metrics["quality"] != "poor" else "poor_quality",
        "id": args.id,
        "out": out_path,
        "extractor": extractor,
        "extractor_version": version,
        "extraction_source": "script",
    }
    payload.update(metrics)
    emit(payload, 0 if metrics["quality"] != "poor" else 23)


if __name__ == "__main__":
    main()
