#!/usr/bin/env python3
"""Validate the literature index against the schemas and cross-check files.

Checks docs/papers/index/bibliography.jsonl and provenance.jsonl for JSON
validity, required fields, types, enums and formats, then warns about
inconsistencies with raw/, text/ and notes/.

Exit codes:
  0  no errors (warnings are allowed)
  1  validation errors
  2  usage or IO error
"""

import argparse
import json
import os
import re
import sys

DATE_TIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$"
)
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def str_or_null(value):
    return value is None or isinstance(value, str)


BIBLIO_FIELDS = [
    ("schema_version", lambda v: v == 1, "must be 1"),
    ("id", lambda v: isinstance(v, str) and v != "", "non-empty string"),
    ("title", lambda v: isinstance(v, str) and v != "", "non-empty string"),
    (
        "authors",
        lambda v: isinstance(v, list)
        and all(isinstance(x, str) and x for x in v),
        "array of non-empty strings",
    ),
    (
        "year",
        lambda v: v is None
        or (isinstance(v, int) and not isinstance(v, bool) and 1000 <= v <= 9999),
        "integer 1000-9999 or null",
    ),
    ("venue", str_or_null, "string or null"),
    ("doi", str_or_null, "string or null"),
    ("arxiv", str_or_null, "string or null"),
    ("openalex_id", str_or_null, "string or null"),
    ("abstract", str_or_null, "string or null"),
    ("source", lambda v: isinstance(v, str) and v != "", "non-empty string"),
    ("query", str_or_null, "string or null"),
    (
        "url",
        lambda v: v is None
        or (isinstance(v, str) and v.startswith(("http://", "https://", "ftp://"))),
        "URL or null",
    ),
    ("license", str_or_null, "string or null"),
    (
        "download_status",
        lambda v: v in ("ok", "paywalled", "failed", "skipped"),
        "one of ok|paywalled|failed|skipped",
    ),
    (
        "extraction_status",
        lambda v: v in ("ok", "unavailable", "failed", "pending"),
        "one of ok|unavailable|failed|pending",
    ),
    (
        "extraction_source",
        lambda v: v in ("mcp_markdown", "script", "none"),
        "one of mcp_markdown|script|none",
    ),
    ("extractor", str_or_null, "string or null"),
    ("extractor_version", str_or_null, "string or null"),
    (
        "extraction_quality",
        lambda v: v in ("good", "partial", "poor", "n/a"),
        "one of good|partial|poor|n/a",
    ),
    (
        "char_count",
        lambda v: v is None
        or (isinstance(v, int) and not isinstance(v, bool) and v >= 0),
        "integer >= 0 or null",
    ),
    (
        "note_status",
        lambda v: v in ("ok", "abstract_only", "missing"),
        "one of ok|abstract_only|missing",
    ),
    (
        "file_sha256",
        lambda v: v is None
        or (isinstance(v, str) and bool(SHA256_RE.match(v))),
        "sha256 hex or null",
    ),
    ("retracted", lambda v: isinstance(v, bool), "boolean"),
    (
        "topics",
        lambda v: isinstance(v, list)
        and all(isinstance(x, str) and x for x in v),
        "array of non-empty strings",
    ),
    (
        "added",
        lambda v: isinstance(v, str) and bool(DATE_TIME_RE.match(v)),
        "ISO 8601 UTC timestamp",
    ),
    (
        "updated",
        lambda v: isinstance(v, str) and bool(DATE_TIME_RE.match(v)),
        "ISO 8601 UTC timestamp",
    ),
]

PROVENANCE_FIELDS = [
    (
        "ts",
        lambda v: isinstance(v, str) and bool(DATE_TIME_RE.match(v)),
        "ISO 8601 UTC timestamp",
    ),
    (
        "event",
        lambda v: v
        in ("search", "download", "extraction", "note", "failure", "user_notified"),
        "one of search|download|extraction|note|failure|user_notified",
    ),
    ("tool", str_or_null, "string or null"),
    ("query", str_or_null, "string or null"),
    (
        "result_count",
        lambda v: v is None
        or (isinstance(v, int) and not isinstance(v, bool) and v >= 0),
        "integer >= 0 or null",
    ),
    ("paper_id", str_or_null, "string or null"),
    ("outcome", lambda v: isinstance(v, str) and v != "", "non-empty string"),
    ("detail", str_or_null, "string or null"),
]


def load_jsonl(path, label, errors):
    records = []
    if not os.path.isfile(path):
        errors.append("%s: file is missing" % label)
        return records
    with open(path, "r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            stripped = line.rstrip("\n")
            if stripped.strip() == "":
                errors.append("%s:%d: blank line" % (label, number))
                continue
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError as exc:
                errors.append("%s:%d: invalid JSON (%s)" % (label, number, exc.msg))
                continue
            if not isinstance(value, dict):
                errors.append("%s:%d: record must be a JSON object" % (label, number))
                continue
            records.append((number, value))
    return records


def check_fields(label, number, record, fields, errors):
    names = [name for name, _, _ in fields]
    for name in names:
        if name not in record:
            errors.append("%s:%d: missing field %s" % (label, number, name))
    for name in record:
        if name not in names:
            errors.append("%s:%d: unexpected field %s" % (label, number, name))
    for name, predicate, description in fields:
        if name in record and not predicate(record[name]):
            errors.append(
                "%s:%d: %s must be %s (got %r)"
                % (label, number, name, description, record[name])
            )


def schema_consistency(schema_dir):
    warnings = []
    pairs = [
        ("bibliography.schema.json", BIBLIO_FIELDS),
        ("provenance.schema.json", PROVENANCE_FIELDS),
    ]
    for filename, fields in pairs:
        path = os.path.join(schema_dir, filename)
        if not os.path.isfile(path):
            warnings.append("schemas/%s is missing; cannot cross-check the validator" % filename)
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                schema = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append("schemas/%s could not be read: %s" % (filename, exc))
            continue
        schema_fields = set(schema.get("properties", {}))
        validator_fields = {name for name, _, _ in fields}
        difference = schema_fields.symmetric_difference(validator_fields)
        if difference:
            warnings.append(
                "schemas/%s and validate_index.py disagree about fields: %s"
                % (filename, ", ".join(sorted(difference)))
            )
        if set(schema.get("required", [])) != validator_fields:
            warnings.append(
                "schemas/%s required fields differ from validate_index.py" % filename
            )
    return warnings


def main():
    parser = argparse.ArgumentParser(description="Validate the paper corpus index.")
    parser.add_argument("--papers-dir", default=os.path.join("docs", "papers"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    errors = []
    warnings = []
    index_dir = os.path.join(args.papers_dir, "index")
    biblio_path = os.path.join(index_dir, "bibliography.jsonl")
    provenance_path = os.path.join(index_dir, "provenance.jsonl")

    biblio = load_jsonl(biblio_path, "bibliography.jsonl", errors)
    provenance = load_jsonl(provenance_path, "provenance.jsonl", errors)

    ids = []
    for number, record in biblio:
        check_fields("bibliography.jsonl", number, record, BIBLIO_FIELDS, errors)
        paper_id = record.get("id")
        if isinstance(paper_id, str) and paper_id:
            if paper_id in ids:
                errors.append(
                    "bibliography.jsonl:%d: duplicate id %s" % (number, paper_id)
                )
            else:
                ids.append(paper_id)
    for number, record in provenance:
        check_fields("provenance.jsonl", number, record, PROVENANCE_FIELDS, errors)

    known = set(ids)
    notes_dir = os.path.join(args.papers_dir, "notes")
    text_dir = os.path.join(args.papers_dir, "text")
    raw_dir = os.path.join(args.papers_dir, "raw")
    for number, record in biblio:
        paper_id = record.get("id")
        if not isinstance(paper_id, str) or not paper_id:
            continue
        note_status = record.get("note_status")
        if note_status in ("ok", "abstract_only") and not os.path.isfile(
            os.path.join(notes_dir, paper_id + ".md")
        ):
            warnings.append(
                "notes/%s.md is missing but note_status is %s"
                % (paper_id, note_status)
            )
        if record.get("extraction_status") == "ok" and not os.path.isfile(
            os.path.join(text_dir, paper_id + ".md")
        ):
            warnings.append(
                "text/%s.md is missing but extraction_status is ok" % paper_id
            )
        if record.get("download_status") == "ok" and not os.path.isfile(
            os.path.join(raw_dir, paper_id + ".pdf")
        ):
            warnings.append(
                "raw/%s.pdf is missing but download_status is ok" % paper_id
            )
    for number, record in provenance:
        paper_id = record.get("paper_id")
        if isinstance(paper_id, str) and paper_id and paper_id not in known:
            warnings.append(
                "provenance.jsonl:%d: unknown paper_id %s" % (number, paper_id)
            )

    warnings.extend(schema_consistency("schemas"))

    if args.json:
        print(
            json.dumps(
                {
                    "papers": len(biblio),
                    "events": len(provenance),
                    "errors": errors,
                    "warnings": warnings,
                },
                ensure_ascii=False,
            )
        )
    else:
        for message in errors:
            print("ERROR " + message)
        for message in warnings:
            print("WARNING " + message)
        print(
            "checked %d papers and %d events: %d error(s), %d warning(s)"
            % (len(biblio), len(provenance), len(errors), len(warnings))
        )
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
