#!/usr/bin/env python3
"""Fetch one approved open-access PDF into the paper corpus.

Downloads a URL (or imports a local file) to docs/papers/raw/<id>.pdf,
verifies that the payload really is a PDF, writes it atomically, and prints
a single JSON object describing the result.

Exit codes:
   0  ok (fetched, imported, or already present with identical content)
  10  usage error
  11  network error
  12  HTTP error (401/403 are reported as "paywalled")
  13  payload is not a PDF
  14  payload exceeds --max-bytes
  15  destination exists with different content and --force was not given
  16  filesystem error
"""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

DEFAULT_OUT_DIR = os.path.join("docs", "papers", "raw")
DEFAULT_MAX_BYTES = 100 * 1024 * 1024
PDF_MAGIC = b"%PDF-"
UNSAFE_ID_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
USER_AGENT = "opencode-researcher/1.0"


class FetchError(Exception):
    code = 11
    status = "error"


class UsageError(FetchError):
    code = 10
    status = "error"


class NetworkError(FetchError):
    code = 11
    status = "network_error"


class HttpError(FetchError):
    code = 12
    status = "http_error"


class Paywalled(FetchError):
    code = 12
    status = "paywalled"


class NotPDF(FetchError):
    code = 13
    status = "not_pdf"


class TooLarge(FetchError):
    code = 14
    status = "too_large"


def emit(payload, code):
    print(json.dumps(payload, ensure_ascii=False))
    sys.exit(code)


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sanitize_id(paper_id):
    cleaned = paper_id.replace("/", "_").replace(":", "_")
    cleaned = UNSAFE_ID_CHARS.sub("_", cleaned).strip("._")
    if not cleaned:
        raise UsageError("paper id is empty after sanitization")
    return cleaned


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_temp(out_dir, chunks, max_bytes):
    handle = None
    tmp = None
    written = 0
    first = True
    try:
        fd, tmp = tempfile.mkstemp(prefix=".fetch-", suffix=".part", dir=out_dir)
        handle = os.fdopen(fd, "wb")
        for chunk in chunks:
            if first:
                if not chunk.startswith(PDF_MAGIC):
                    raise NotPDF("payload does not start with %PDF-")
                first = False
            written += len(chunk)
            if written > max_bytes:
                raise TooLarge("payload exceeds %d bytes" % max_bytes)
            handle.write(chunk)
        if first:
            raise NotPDF("payload is empty")
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        handle = None
        return tmp, written
    except Exception:
        if handle is not None:
            handle.close()
        if tmp is not None and os.path.exists(tmp):
            os.unlink(tmp)
        raise


def fetch_url(url, out_dir, max_bytes):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UsageError("only http and https URLs are allowed")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        response = urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise Paywalled("HTTP %d (login or paywall)" % exc.code)
        raise HttpError("HTTP %d" % exc.code)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NetworkError(str(exc))
    with response:
        content_type = response.headers.get("Content-Type", "")
        final_url = response.geturl()
        tmp, size = write_temp(
            out_dir, iter(lambda: response.read(262144), b""), max_bytes
        )
    return tmp, size, content_type.split(";")[0].strip().lower(), final_url


def import_file(path, out_dir, max_bytes):
    if not os.path.isfile(path):
        raise UsageError("file not found: %s" % path)
    with open(path, "rb") as source:
        head = source.read(len(PDF_MAGIC))
        if not head.startswith(PDF_MAGIC):
            raise NotPDF("file does not start with %PDF-")
        source.seek(0)
        tmp, size = write_temp(
            out_dir, iter(lambda: source.read(262144), b""), max_bytes
        )
    return tmp, size, "application/pdf", None


def main():
    parser = argparse.ArgumentParser(
        description="Fetch one approved PDF into docs/papers/raw/"
    )
    parser.add_argument("--id", required=True, help="paper id used for the file name")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url", help="approved open-access PDF URL")
    source.add_argument("--from-file", help="existing PDF file to import")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace an existing PDF whose content differs",
    )
    args = parser.parse_args()

    try:
        paper_id = sanitize_id(args.id)
        out_dir = args.out_dir
        os.makedirs(out_dir, exist_ok=True)
        if args.url:
            tmp, size, content_type, final_url = fetch_url(
                args.url, out_dir, args.max_bytes
            )
        else:
            tmp, size, content_type, final_url = import_file(
                args.from_file, out_dir, args.max_bytes
            )
        new_hash = sha256_file(tmp)
        dest = os.path.join(out_dir, paper_id + ".pdf")
        if os.path.exists(dest):
            existing_hash = sha256_file(dest)
            if existing_hash == new_hash:
                os.unlink(tmp)
                emit(
                    {
                        "status": "exists",
                        "id": paper_id,
                        "path": dest,
                        "sha256": new_hash,
                        "bytes": size,
                    },
                    0,
                )
            if not args.force:
                os.unlink(tmp)
                emit(
                    {
                        "status": "conflict",
                        "id": paper_id,
                        "path": dest,
                        "error": "destination exists with different content; rerun with --force to replace",
                        "existing_sha256": existing_hash,
                        "new_sha256": new_hash,
                    },
                    15,
                )
        os.replace(tmp, dest)
        emit(
            {
                "status": "ok",
                "id": paper_id,
                "path": dest,
                "sha256": new_hash,
                "bytes": size,
                "content_type": content_type,
                "final_url": final_url,
                "retrieved_at": utc_now(),
            },
            0,
        )
    except FetchError as exc:
        emit({"status": exc.status, "error": str(exc)}, exc.code)
    except OSError as exc:
        emit({"status": "io_error", "error": str(exc)}, 16)


if __name__ == "__main__":
    main()
