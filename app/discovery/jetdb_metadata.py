"""Read Access object counts with the bundled jetdb CLI."""
from __future__ import annotations

import csv
import io
import re
import subprocess
from pathlib import Path


def _run(executable: str | Path, *arguments: str, timeout_s: float) -> str:
    result = subprocess.run(
        [str(executable), *arguments], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout_s, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "jetdb metadata extraction failed")
    return result.stdout


def _parse_table_listing(output: str) -> tuple[list[dict], list[dict]]:
    tables = []
    for line in output.splitlines():
        parts = re.split(r"(?:\t+|\s{2,})", line.strip(), maxsplit=1)
        if len(parts) != 2:
            continue
        object_type, name = parts[0].strip().lower(), parts[1].strip()
        if not name:
            continue
        if object_type == "table":
            tables.append({"name": name, "rows": None})
    return tables


def _parse_linked_tables(output: str) -> list[dict]:
    linked_tables = []
    for row in csv.DictReader(io.StringIO(output)):
        if row.get("Type", "").strip() != "6":
            continue
        name = (row.get("Name") or "").strip()
        if not name:
            continue
        connection = (row.get("Connect") or "").strip()
        linked_tables.append({
            "name": name,
            "linked_db": (row.get("Database") or "").strip() or connection,
            "linked_table": (row.get("ForeignName") or "").strip(),
            "type": "odbc" if connection else "linked",
        })
    return linked_tables


def _count_relationships(output: str) -> int:
    names = set()
    for line in output.splitlines():
        if "->" not in line:
            continue
        description = line.split("->", 1)[0].strip()
        name = re.split(r"\s{2,}", description, maxsplit=1)[0].strip()
        if name:
            names.add(name.casefold())
    return len(names)


def _count_names(output: str) -> int:
    return sum(bool(line.strip()) for line in output.splitlines())


def extract_access_metadata(
    executable: str | Path,
    database_path: str | Path,
    timeout_s: float = 30.0,
) -> dict:
    """Return table, link, saved-query, and relationship facts for one database."""
    database = str(database_path)
    tables_output = _run(
        executable, "tables", "--show-type-name", database, timeout_s=timeout_s,
    )
    schema_output = _run(executable, "schema", database, timeout_s=timeout_s)
    queries_output = _run(
        executable, "queries", "list", database, timeout_s=timeout_s,
    )
    objects_output = _run(
        executable, "export", "--system-columns", database, "MSysObjects",
        timeout_s=timeout_s,
    )
    tables = _parse_table_listing(tables_output)
    linked_tables = _parse_linked_tables(objects_output)
    return {
        "readable": True,
        "error_category": "success",
        "tables": tables,
        "table_count": len(tables),
        "local_table_count": len(tables),
        "linked_tables": linked_tables,
        "linked_table_count": len(linked_tables),
        "query_count": _count_names(queries_output),
        "relationship_count": _count_relationships(schema_output),
    }