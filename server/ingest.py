"""Universal Semantic Ingestion (Phase 2.1).

The format is not the identity. The format is not the meaning. The format is
not the persistence. AETHER accepts heterogeneous representations and
normalizes them into the Canonical AETHER Record — Identity, Relationships,
State, Evolution, Persistence — without requiring external systems to conform
to a specific data representation.

Pipeline (every ingestion takes the same path; no bypasses):

    External Source → Parser → Normalizer → Canonical Record
      → Identity Assignment → Relationship Discovery → Persistence
      → Behavioral Processing (via the standard operation engine)

Guarantees:

* **Deterministic identity** — ids derive from a SHA-1 of the normalized
  structure (path, name, type), never from the source format, wall-clock
  time, or randomness. Identical information in any supported format
  produces identical semantic entities.
* **Format-independence** — the normalizer only ever sees the node tree;
  source formats cannot leak into semantics (source format is recorded in
  the ingestion *report*, never in entity data).
* **No silent replacement** — re-ingesting identical content is a no-op;
  conflicting content is reported and skipped (Identity may not be replaced).
* **Behavioral parity** — ingestion compiles to the standard operation
  contract, so events, automation, state history, lineage, and
  reconstruction behave identically regardless of originating format.

Supported formats: JSON, NDJSON (JSON Lines), YAML, TOML, XML, CSV, plain
text, Markdown, SQL export data, and Python values (dicts/lists/scalars —
the native path for programmatic ingestion). Future formats (GraphML, RDF,
JSON-LD, OpenAPI, Kubernetes, ...) extend by adding one parser function to
the registry; nothing downstream changes.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from typing import Any

import yaml

from server import config as aconfig, db
from server import engine

# --------------------------------------------------------------------------- #
# node IR — the format-independent intermediate representation
# --------------------------------------------------------------------------- #
def _node(
    name: str,
    *,
    type_hint: str | None = None,
    props: dict[str, Any] | None = None,
    children: list[dict[str, Any]] | None = None,
    refs: list[tuple[str, Any]] | None = None,
    purpose: str | None = None,
    state: str | None = None,
) -> dict[str, Any]:
    """One semantic candidate.

    ``name``      display name (may be overridden by a ``name`` prop)
    ``type_hint`` classification suggested by the source structure
    ``props``     scalar key/value facts (become metadata)
    ``children``  nested nodes (become ``Contains`` relationships)
    ``refs``      ``(relationship_type, target)`` declarations; target is a
                  name/key string or an ``("fk", table, value)`` foreign key
    ``purpose``   descriptive text (becomes the entity purpose)
    ``state``     explicit state from the source, when valid
    """
    return {
        "name": name,
        "type_hint": type_hint,
        "props": props if props is not None else {},
        "children": children if children is not None else [],
        "refs": refs if refs is not None else [],
        "purpose": purpose,
        "state": state,
    }


def _singular(word: str) -> str:
    """Naive but deterministic singularization for type hints."""
    w = word.strip()
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _cap(word: str) -> str:
    w = (word or "").strip()
    return w[:1].upper() + w[1:] if w else w


def _clean_key(key: str) -> str:
    return re.sub(r"\s+", " ", str(key)).strip()


# Reference keys: a source property that *declares a relationship* rather than
# describes one. Fixed table, deliberately small, fully deterministic.
# Key direction: the property lives on the source entity and points at the
# target ("part_of" inverts: the target contains the source).
KEY_RELATIONSHIPS: dict[str, str] = {
    "depends_on": "Depends_On",
    "requires": "Depends_On",
    "uses": "Uses",
    "owns": "Owns",
    "protects": "Protects",
    "maintains": "Maintains",
    "triggers": "Triggers",
    "observes": "Observes",
    "monitors": "Monitors",
    "learns_from": "Learns_From",
    "delegates_to": "Delegates_To",
    "coordinates_with": "Coordinates_With",
    "governs": "Governs",
    "reports_to": "Reports_To",
    "extends": "Extends",
    "communicates_with": "Communicates_With",
    "connected_to": "Connected_To",
    "reconstructs": "Reconstructs",
    "contains": "Contains",
    "children": "Contains",
}
INVERTED_KEY_RELATIONSHIPS: dict[str, str] = {
    # "part_of": X -> the referenced target Contains X.
    "part_of": "Contains",
    "parent": "Contains",
    "hosted_on": "Hosts",
}

PURPOSE_KEYS = ("purpose", "description", "summary")
NAME_KEYS = ("name", "title", "label")

# --------------------------------------------------------------------------- #
# structured value → node tree (JSON / YAML / TOML / NDJSON / Python)
# --------------------------------------------------------------------------- #
def _value_node(name: str, value: Any, type_hint: str | None = None) -> dict[str, Any]:
    """Convert an arbitrary Python value into a node subtree."""
    if isinstance(value, dict):
        props: dict[str, Any] = {}
        children: list[dict[str, Any]] = []
        refs: list[tuple[str, Any]] = []
        purpose: str | None = None
        state: str | None = None
        for raw_key, raw_val in value.items():
            key = _clean_key(raw_key)
            lower = key.lower().replace(" ", "_").replace("-", "_")
            rel_type = KEY_RELATIONSHIPS.get(lower)
            inv_type = INVERTED_KEY_RELATIONSHIPS.get(lower)
            if isinstance(raw_val, (str, int, float, bool)) or raw_val is None:
                scalar = "" if raw_val is None else str(raw_val)
                if rel_type and isinstance(raw_val, str) and scalar.strip():
                    refs.append((rel_type, scalar.strip()))
                    continue  # relationship declaration, not a fact
                if inv_type and isinstance(raw_val, str) and scalar.strip():
                    refs.append((inv_type, ("parent_ref", scalar.strip())))
                    continue
                if lower == "state" and isinstance(raw_val, str) and raw_val.strip():
                    state = raw_val.strip()
                    continue
                if lower in PURPOSE_KEYS and isinstance(raw_val, str) and raw_val.strip():
                    purpose = raw_val.strip()
                    continue
                props[key] = raw_val
            elif isinstance(raw_val, list):
                if raw_val and all(
                    isinstance(x, (str, int, float, bool)) or x is None for x in raw_val
                ):
                    str_vals = [("" if x is None else str(x)).strip() for x in raw_val]
                    if rel_type and all(str_vals):
                        refs.extend((rel_type, v) for v in str_vals)
                        continue
                    props[key] = raw_val
                    continue
                child_type = _cap(_singular(key))
                for index, item in enumerate(raw_val):
                    children.append(
                        _value_node(f"{_singular(key)} {index + 1}", item, type_hint=child_type)
                    )
            elif isinstance(raw_val, dict):
                children.append(_value_node(key, raw_val, type_hint=_cap(_singular(key))))
            else:
                props[key] = str(raw_val)
        return _node(name, type_hint=type_hint, props=props, children=children,
                     refs=refs, purpose=purpose, state=state)

    if isinstance(value, list):
        child_type = _cap(_singular(name)) if name else None
        children = [
            _value_node(f"{_singular(name)} {i + 1}" if name else f"Item {i + 1}", item,
                        type_hint=child_type)
            for i, item in enumerate(value)
        ]
        return _node(name or "List", type_hint=type_hint, children=children)

    # scalar
    return _node(name or "Value", type_hint=type_hint, props={"value": value})


# --------------------------------------------------------------------------- #
# parsers — each returns a root node; no parser touches semantics
# --------------------------------------------------------------------------- #
def parse_json(text: str) -> dict[str, Any]:
    value = json.loads(text)
    if isinstance(value, dict) and len(value) == 1:
        only_key, only_val = next(iter(value.items()))
        return _value_node(_clean_key(only_key), only_val, type_hint=_cap(_singular(str(only_key))))
    return _value_node("Source", value)


def parse_ndjson(text: str) -> dict[str, Any]:
    records: list[Any] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        records.append(json.loads(stripped))
    root = _node("Source", type_hint="Record")
    for index, record in enumerate(records):
        root["children"].append(_value_node(f"Record {index + 1}", record, type_hint="Record"))
    return root


def parse_yaml(text: str) -> dict[str, Any]:
    value = yaml.safe_load(text)
    if isinstance(value, dict) and len(value) == 1:
        only_key, only_val = next(iter(value.items()))
        return _value_node(_clean_key(str(only_key)), only_val,
                           type_hint=_cap(_singular(str(only_key))))
    return _value_node("Source", value)


def parse_toml(text: str) -> dict[str, Any]:
    value = tomllib.loads(text)
    if len(value) == 1:
        only_key, only_val = next(iter(value.items()))
        if isinstance(only_val, dict):
            return _value_node(_clean_key(only_key), only_val,
                               type_hint=_cap(_singular(only_key)))
    return _value_node("Source", value)


def parse_xml(text: str) -> dict[str, Any]:
    """XML → the same value shape as JSON, so identical information in XML
    and JSON normalizes into identical semantic entities.

    Mapping: attributes and scalar child elements become keys; repeated
    scalar children become a list; structural children become nested values
    (repeated structural children become a list); element text is the value
    when the element carries nothing else.
    """
    root_el = ET.fromstring(text)

    def element_value(el: ET.Element) -> Any:
        children = list(el)
        inner_text = (el.text or "").strip()
        if not children and not el.attrib:
            return inner_text
        out: dict[str, Any] = {}
        for attr_key, attr_val in el.attrib.items():
            out[_clean_key(attr_key)] = attr_val
        if children:
            groups: list[tuple[str, list[ET.Element]]] = []
            for child in children:
                if groups and groups[-1][0] == child.tag:
                    groups[-1][1].append(child)
                else:
                    groups.append((child.tag, [child]))
            for tag, elements in groups:
                values = [element_value(child) for child in elements]
                out[_clean_key(tag)] = values[0] if len(values) == 1 else values
        if inner_text:
            out["text"] = inner_text
        return out

    value = {_clean_key(root_el.tag): element_value(root_el)}
    only_key, only_val = next(iter(value.items()))
    return _value_node(_clean_key(str(only_key)), only_val, type_hint=_cap(_singular(str(only_key))))


def parse_csv(text: str) -> dict[str, Any]:
    rows = [r for r in csv.reader(io.StringIO(text)) if any((c or "").strip() for c in r)]
    if not rows:
        raise ValueError("csv: no data rows found")
    header = [(h or "").strip() for h in rows[0]]
    table = _node("Table", type_hint="Table", props={"columns": list(header)})
    for index, row in enumerate(rows[1:]):
        padded = list(row) + [""] * (len(header) - len(row))
        props = {header[i]: padded[i] for i in range(len(header)) if header[i]}
        name_key = next((c for c in ("name", "Name", "id", "ID") if c in props), None)
        display = str(props[name_key]).strip() if name_key and str(props[name_key]).strip() else f"Row {index + 1}"
        table["children"].append(_node(display, type_hint="Record", props=props))
    return table


_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_BULLET = re.compile(r"^[-*+]\s+(.+)$")


def parse_markdown(text: str) -> dict[str, Any]:
    root = _node("Document", type_hint="Document")
    # stack of (level, node, purpose_lines)
    stack: list[tuple[int, dict[str, Any], list[str]]] = [(-1, root, [])]
    in_fence = False
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if line.strip().startswith("```"):
            in_fence = not in_fence
            stack[-1][2].append(line)
            continue
        if in_fence:
            stack[-1][2].append(line)
            continue
        heading = _HEADING.match(line.strip())
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()
            while len(stack) > 1 and stack[-1][0] >= level:
                _, done, lines = stack.pop()
                done["purpose"] = "\n".join(lines).strip() or None
            node = _node(title, type_hint="Section")
            stack[-1][1]["children"].append(node)
            stack.append((level, node, []))
            continue
        bullet = _BULLET.match(line.strip())
        if bullet and stack[-1][0] >= 0:
            stack[-1][1]["children"].append(_node(bullet.group(1).strip(), type_hint="Item"))
            continue
        if line.strip():
            stack[-1][2].append(line)
    while len(stack) > 1:
        _, done, lines = stack.pop()
        done["purpose"] = "\n".join(lines).strip() or None
    root["purpose"] = "\n".join(stack[0][2]).strip() or None
    return root


def parse_text(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if not stripped:
        raise ValueError("text: nothing to ingest")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", stripped) if b.strip()]
    if len(blocks) <= 1:
        return _node("Text", type_hint="Document", purpose=stripped)
    root = _node("Text", type_hint="Document")
    for index, block in enumerate(blocks):
        root["children"].append(_node(f"Paragraph {index + 1}", type_hint="Paragraph", purpose=block))
    return root


# --------------------------------------------------------------------------- #
# SQL export parser (CREATE TABLE + INSERT INTO ... VALUES; dump-style)
# --------------------------------------------------------------------------- #
_SQL_COMMENT = re.compile(r"--.*?$|/\*.*?\*/", re.MULTILINE | re.DOTALL)
_CREATE_TABLE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"\[]?([\w .]+)[`\"\]]?\s*\((.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)
_INSERT_INTO = re.compile(
    r"INSERT\s+INTO\s+[`\"\[]?([\w .]+)[`\"\]]?\s*(?:\(([^)]*)\))?\s*VALUES\s*(.*?);",
    re.IGNORECASE | re.DOTALL,
)
_SQL_CONSTRAINT = re.compile(
    r"^\s*(PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE|KEY|INDEX|CONSTRAINT|CHECK)\b", re.IGNORECASE
)


def _split_sql_fields(body: str) -> list[str]:
    fields, depth, current, in_str = [], 0, [], False
    index = 0
    while index < len(body):
        ch = body[index]
        if in_str:
            if ch == "'" and index + 1 < len(body) and body[index + 1] == "'":
                current.append("''")
                index += 2
                continue
            if ch == "'":
                in_str = False
            current.append(ch)
        elif ch == "'":
            in_str = True
            current.append(ch)
        elif ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            fields.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        index += 1
    if current and "".join(current).strip():
        fields.append("".join(current).strip())
    return fields


def _parse_sql_value(raw: str) -> Any:
    raw = raw.strip()
    if raw.upper() == "NULL":
        return None
    if raw.startswith("'") and raw.endswith("'") and len(raw) >= 2:
        return raw[1:-1].replace("''", "'")
    if re.fullmatch(r"-?\d+", raw):
        return int(raw)
    if re.fullmatch(r"-?\d*\.\d+", raw):
        return float(raw)
    return raw


def _sql_tuples(values_body: str) -> list[list[Any]]:
    """Parse ``(v1, v2), (v3, v4)`` into lists of python values."""
    tuples: list[list[Any]] = []
    depth = 0
    current: list[str] = []
    field: list[str] = []
    in_str = False
    index = 0
    while index < len(values_body):
        ch = values_body[index]
        if in_str:
            field.append(ch)
            if ch == "'":
                if index + 1 < len(values_body) and values_body[index + 1] == "'":
                    field.append("'")
                    index += 2
                    continue
                in_str = False
        elif ch == "'":
            in_str = True
            field.append(ch)
        elif ch == "(":
            depth += 1
            if depth == 1:
                field = []
            else:
                field.append(ch)
        elif ch == ")":
            depth -= 1
            if depth == 0:
                current.append("".join(field))
                # ``current`` already holds the split field strings.
                tuples.append([_parse_sql_value(v) for v in current])
                current = []
                field = []
            else:
                field.append(ch)
        elif ch == "," and depth == 1:
            current.append("".join(field))
            field = []
        elif depth >= 1:
            field.append(ch)
        index += 1
    return tuples


def parse_sql(text: str) -> dict[str, Any]:
    cleaned = _SQL_COMMENT.sub("", text)
    tables: dict[str, dict[str, Any]] = {}

    for match in _CREATE_TABLE.finditer(cleaned):
        name = match.group(1).strip().strip("`\"[]")
        body = match.group(2)
        columns: list[str] = []
        for field in _split_sql_fields(body):
            if _SQL_CONSTRAINT.match(field):
                continue
            token = field.strip().strip(",`\"[]").split()
            if token:
                columns.append(token[0].strip("`\"[]"))
        tables[name] = {"columns": columns, "rows": []}

    for match in _INSERT_INTO.finditer(cleaned):
        name = match.group(1).strip().strip("`\"[]")
        explicit_cols = [c.strip().strip("`\"[]") for c in (match.group(2) or "").split(",") if c.strip()]
        entry = tables.setdefault(name, {"columns": explicit_cols, "rows": []})
        cols = explicit_cols or entry["columns"]
        for values in _sql_tuples(match.group(3) or ""):
            if cols and len(values) == len(cols):
                entry["rows"].append(dict(zip(cols, values)))
            else:
                entry["rows"].append({f"column_{i + 1}": v for i, v in enumerate(values)})

    if not tables:
        raise ValueError("sql: no CREATE TABLE or INSERT INTO statements found")

    root = _node("SQL Export", type_hint="Database")
    for table_name in sorted(tables):
        entry = tables[table_name]
        table_node = _node(table_name, type_hint="Table",
                           props={"columns": entry["columns"]} if entry["columns"] else {})
        rows = entry["rows"]
        pk_column = next((c for c in ("id", "ID", f"{_singular(table_name)}_id") if any(c in r for r in rows)), None)
        for index, row in enumerate(rows):
            props = {_clean_key(k): v for k, v in row.items()}
            pk_value = props.get(pk_column) if pk_column else None
            display = f"{_singular(table_name)} {pk_value}" if pk_value is not None else f"{table_name} row {index + 1}"
            row_node = _node(str(display), type_hint=_cap(_singular(table_name)), props=props)
            # Foreign keys: <column>_id referencing another ingested table.
            for col, val in props.items():
                if isinstance(val, (str, int)) and col.endswith("_id") and col != pk_column:
                    base = col[:-3]
                    referenced = next(
                        (t for t in tables
                         if t.lower() == base.lower()
                         or _singular(t).lower() == base.lower()
                         or t.lower() == f"{base.lower()}s"),
                        None,
                    )
                    if referenced is not None:
                        row_node["refs"].append(("Depends_On", ("fk", referenced, val)))
            table_node["children"].append(row_node)
        root["children"].append(table_node)
    return root


PARSERS: dict[str, Any] = {
    "json": parse_json,
    "ndjson": parse_ndjson,
    "yaml": parse_yaml,
    "toml": parse_toml,
    "xml": parse_xml,
    "csv": parse_csv,
    "markdown": parse_markdown,
    "text": parse_text,
    "sql": parse_sql,
}

FORMAT_ALIASES: dict[str, str] = {
    "json": "json", "ndjson": "ndjson", "jsonl": "ndjson", "jsonlines": "ndjson",
    "yaml": "yaml", "yml": "yaml", "toml": "toml", "xml": "xml", "csv": "csv",
    "markdown": "markdown", "md": "markdown", "text": "text", "txt": "text",
    "plain": "text", "plaintext": "text", "sql": "sql",
}


_CSV_HEADER = re.compile(r"^[^,\n\r]+(?:,[^,\n\r]+)+\s*$")
_SQL_KEYWORD = re.compile(r"\b(CREATE\s+TABLE|INSERT\s+INTO)\b", re.IGNORECASE)


def detect_format(text: str) -> str:
    """Detect the source format from content alone (deterministic order)."""
    stripped = text.strip()
    if not stripped:
        raise ValueError("ingest: content is empty")
    try:
        json.loads(stripped)
        return "json" if "\n" not in stripped or isinstance(json.loads(stripped), (dict, list)) else "ndjson"
    except Exception:
        pass
    lines = [l for l in stripped.splitlines() if l.strip()]
    if len(lines) > 1:
        try:
            for line in lines:
                json.loads(line.strip())
            return "ndjson"
        except Exception:
            pass
    if stripped.startswith("<"):
        try:
            ET.fromstring(stripped)
            return "xml"
        except Exception:
            pass
    try:
        tomllib.loads(stripped)
        return "toml"
    except Exception:
        pass
    if _SQL_KEYWORD.search(stripped):
        return "sql"
    # CSV: a header of >=2 comma-separated columns, and every data line with
    # the same field count (single-column CSV is indistinguishable from text;
    # pass format="csv" explicitly for that case).
    if len(lines) > 1 and all(_CSV_HEADER.match(line) for line in lines[:2]):
        counts = {line.count(",") for line in lines}
        if len(counts) == 1 and next(iter(counts)) >= 1:
            return "csv"
    if any(_HEADING.match(line.strip()) for line in lines):
        return "markdown"
    looks_structured = "\n" in stripped and (re.search(r"^\s*[\w .-]+\s*:", stripped, re.MULTILINE) or "---" in stripped)
    if looks_structured:
        try:
            value = yaml.safe_load(stripped)
            if isinstance(value, (dict, list)):
                return "yaml"
        except Exception:
            pass
    return "text"


# --------------------------------------------------------------------------- #
# normalizer — node tree → Canonical AETHER Record
# --------------------------------------------------------------------------- #
def _stable_id(kind: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return f"{kind}_" + hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:12]


def normalize(root: dict[str, Any], cfg: dict[str, Any], *, root_name: str | None = None) -> dict[str, Any]:
    """Walk the node tree and produce the Canonical AETHER Record.

    Output shape (all deterministic):

        {"entities": [{key, id, name, type, purpose, state, metadata}],
         "relationships": [{type, source_id, target_id}],
         "unresolved": [{source, type, target}]}
    """
    valid_states = set(cfg.get("states") or [])
    default_type = (cfg.get("default_entity_types") or ["Node"])[0]
    entities: dict[str, dict[str, Any]] = {}
    relationships: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    order: list[str] = []

    def display_name(node: dict[str, Any]) -> str:
        props = node["props"]
        for key in (*NAME_KEYS, "id", "ID"):
            value = props.get(key)
            if isinstance(value, (str, int, float)) and str(value).strip():
                return str(value).strip()
        return (node["name"] or "").strip() or default_type

    def entity_type(node: dict[str, Any]) -> str:
        hint = node.get("type_hint")
        return _cap(hint) if hint else default_type

    def walk(node: dict[str, Any], path: str) -> str:
        nonlocal order
        key = path or "root"
        name = display_name(node)
        etype = entity_type(node)
        metadata = {k: v for k, v in node["props"].items()}
        purpose = (node.get("purpose") or "").strip()
        state = node.get("state")
        if state not in valid_states:
            state = "Active"
        identity_payload = {"path": key, "name": name, "type": etype}
        entity_id = _stable_id("ing", identity_payload)
        if key not in entities:
            entities[key] = {
                "key": key,
                "id": entity_id,
                "name": name,
                "type": etype,
                "purpose": purpose,
                "state": state,
                "metadata": metadata,
                "refs": list(node.get("refs") or []),
            }
            order.append(key)
        for child in node.get("children") or []:
            child_path = f"{key}/{_clean_key(child.get('name') or 'child').lower()}"
            child_key = walk(child, child_path)
            relationships.append({"type": "Contains", "source_id": entity_id, "target_id": entities[child_key]["id"]})
        return key

    root_name = root_name or (root.get("name") or "Source")
    walk(root, "")

    # Relationship discovery pass 2: declared references. Targets resolve
    # deterministically: display name, then full key, then the key's last
    # segment ("db" resolves to the entity whose source path ends in /db
    # even when its display name is "Database").
    by_name: dict[str, str] = {}
    for key in order:
        entity = entities[key]
        by_name.setdefault(entity["name"].strip().lower(), key)
    for key in order:
        segment = key.rsplit("/", 1)[-1].strip().lower()
        if segment:
            by_name.setdefault(segment, key)
    for key in order:
        by_name.setdefault(key.lower(), key)
    declared: list[tuple[str, str, Any]] = []
    for key in order:
        entity = entities[key]
        for rel_type, target in entity["refs"]:
            declared.append((key, rel_type, target))

    def resolve(source_key: str, rel_type: str, target: Any) -> None:
        source_id = entities[source_key]["id"]
        # Foreign-key reference: ("fk", table, value)
        if isinstance(target, tuple) and target and target[0] == "fk":
            _, table, value = target
            for key in order:
                candidate = entities[key]
                if candidate["type"].lower() == _singular(table).lower() or \
                   _singular(candidate["type"].lower()) == _singular(str(table).lower()):
                    pk = candidate["metadata"].get("id")
                    if pk is not None and str(pk) == str(value):
                        relationships.append(
                            {"type": rel_type, "source_id": source_id, "target_id": candidate["id"]}
                        )
                        return
            unresolved.append({"source": source_key, "type": rel_type, "target": f"{table}:{value}"})
            return
        if isinstance(target, tuple) and target and target[0] == "parent_ref":
            needle = str(target[1]).strip().lower()
            target_key = by_name.get(needle)
            if target_key is None:
                unresolved.append({"source": source_key, "type": rel_type, "target": str(target[1])})
                return
            relationships.append(
                {"type": rel_type, "source_id": entities[target_key]["id"], "target_id": source_id}
            )
            return
        needle = str(target).strip()
        target_key = by_name.get(needle.lower())
        if target_key is None:
            # also allow exact key references
            if needle in entities:
                target_key = needle
            else:
                unresolved.append({"source": source_key, "type": rel_type, "target": needle})
                return
        if target_key == source_key:
            return  # self-reference is not a relationship
        relationships.append(
            {"type": rel_type, "source_id": source_id, "target_id": entities[target_key]["id"]}
        )

    for source_key, rel_type, target in declared:
        resolve(source_key, rel_type, target)

    # Deterministic relationship de-duplication, preserving first occurrence.
    seen: set[tuple[str, str, str]] = set()
    unique_relationships: list[dict[str, Any]] = []
    for rel in relationships:
        marker = (rel["type"], rel["source_id"], rel["target_id"])
        if marker in seen:
            continue
        seen.add(marker)
        unique_relationships.append(rel)

    return {
        "entities": [entities[key] for key in order],
        "relationships": unique_relationships,
        "unresolved": unresolved,
    }


# --------------------------------------------------------------------------- #
# persistence — canonical record → standard operations → engine
# --------------------------------------------------------------------------- #
def _canonical_fingerprint(entity: dict[str, Any]) -> str:
    return json.dumps(
        {
            "name": entity["name"],
            "type": entity["type"],
            "purpose": entity["purpose"],
            "state": entity["state"],
            "metadata": entity["metadata"],
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )


def compile_operations(canonical: dict[str, Any], existing_entities: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compile the canonical record into create ops.

    Returns ``(ops, skipped, conflicts)``. Re-ingesting identical content is a
    no-op (skipped); conflicting content for an existing identity is reported
    and skipped — Identity may not be replaced.
    """
    ops: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    live_ids = {e["id"] for e in canonical["entities"]}

    for entity in canonical["entities"]:
        entity_id = entity["id"]
        if entity_id in existing_entities:
            existing = existing_entities[entity_id]
            fingerprint = _canonical_fingerprint(entity)
            existing_fingerprint = json.dumps(
                {
                    "name": existing.get("name"),
                    "type": existing.get("type"),
                    "purpose": existing.get("purpose"),
                    "state": existing.get("state"),
                    "metadata": existing.get("metadata") or {},
                },
                sort_keys=True,
                ensure_ascii=False,
                default=str,
            )
            if fingerprint == existing_fingerprint:
                skipped.append({"kind": "entity", "id": entity_id, "name": entity["name"]})
            else:
                conflicts.append(
                    {
                        "kind": "entity",
                        "id": entity_id,
                        "name": entity["name"],
                        "note": "identity exists with different content; ingestion never replaces identity",
                    }
                )
            continue
        ops.append(
            {
                "id": f"op_ing_e_{len(ops)}",
                "kind": "create_entity",
                "payload": {
                    "id": entity_id,
                    "name": entity["name"],
                    "type": entity["type"],
                    "purpose": entity["purpose"],
                    "metadata": entity["metadata"],
                    "state": entity["state"],
                },
            }
        )

    existing_relationships = {
        (r["type"], r["source"], r["target"])
        for r in db.table_rows("relationships")
    }
    created_rel_keys: set[tuple[str, str, str]] = set()
    for rel in canonical["relationships"]:
        if rel["source_id"] in existing_entities and rel["target_id"] in existing_entities:
            skipped.append({"kind": "relationship", "type": rel["type"], "target": rel["target_id"]})
            continue
        marker = (rel["type"], rel["source_id"], rel["target_id"])
        if marker in existing_relationships or marker in created_rel_keys:
            skipped.append({"kind": "relationship", "type": rel["type"], "target": rel["target_id"]})
            continue
        created_rel_keys.add(marker)
        rel_id = _stable_id("rel_ing", {"type": rel["type"], "source": rel["source_id"], "target": rel["target_id"]})
        ops.append(
            {
                "id": f"op_ing_r_{len(ops)}",
                "kind": "create_relationship",
                "payload": {
                    "id": rel_id,
                    "type": rel["type"],
                    "source": rel["source_id"],
                    "target": rel["target_id"],
                    "metadata": {"via": "ingestion"},
                },
            }
        )
    return ops, skipped, conflicts


def ingest(
    content: str,
    format_hint: str | None = None,
    *,
    dry_run: bool = False,
    root_name: str | None = None,
) -> dict[str, Any]:
    """Ingest external content into the semantic universe.

    Args:
        content: raw source text in any supported format.
        format_hint: optional explicit format (aliases allowed); detection
            runs when omitted.
        dry_run: normalize and report without persisting (preview).
        root_name: optional override for the root entity name.

    Returns:
        Report with format, canonical counts, applied/skipped/conflicts,
        unresolved references and (when persisted) the batch revision.
    """
    if not isinstance(content, str) or not content.strip():
        raise ValueError("ingest: content must be a non-empty string")

    fmt = None
    if format_hint:
        fmt = FORMAT_ALIASES.get(str(format_hint).strip().lower())
        if fmt is None:
            raise ValueError(
                f"ingest: unknown format {format_hint!r}; supported: {', '.join(sorted(set(FORMAT_ALIASES)))}"
            )
    else:
        fmt = detect_format(content)

    parser = PARSERS[fmt]
    root = parser(content)
    cfg = aconfig.get_config()
    canonical = normalize(root, cfg, root_name=root_name)

    report: dict[str, Any] = {
        "ok": True,
        "format": fmt,
        "dry_run": bool(dry_run),
        "canonical": {
            "entities": len(canonical["entities"]),
            "relationships": len(canonical["relationships"]),
        },
        "entities": [
            {
                "id": e["id"],
                "name": e["name"],
                "type": e["type"],
                "state": e["state"],
                "purpose": e["purpose"],
                "metadata": e["metadata"],
            }
            for e in canonical["entities"]
        ],
        "relationships": [
            {"type": r["type"], "source": r["source_id"], "target": r["target_id"]}
            for r in canonical["relationships"]
        ],
        "unresolved_references": canonical["unresolved"],
    }

    if dry_run:
        report["created"] = {"entities": 0, "relationships": 0}
        report["skipped"] = []
        report["conflicts"] = []
        report["automation"] = []
        return report

    existing_entities = {e["id"]: e for e in db.table_rows("entities")}
    ops, skipped, conflicts = compile_operations(canonical, existing_entities)
    result = engine.apply_operations(ops)
    automation = [r for r in result.get("results", []) if r.get("id") == "automation"]
    if not result.get("ok"):
        return {
            **report,
            "ok": False,
            "error": result.get("error"),
            "created": {"entities": 0, "relationships": 0},
            "skipped": skipped,
            "conflicts": conflicts,
            "automation": [],
        }
    created_entities = sum(1 for r in result.get("results", []) if r.get("entity_id"))
    created_relationships = sum(1 for r in result.get("results", []) if r.get("relationship_id"))
    report.update(
        {
            "created": {"entities": created_entities, "relationships": created_relationships},
            "skipped": skipped,
            "conflicts": conflicts,
            # Behavioral processing happened through the standard batch-end
            # automation pass — surfaced so callers can audit it.
            "automation": automation[0].get("fired") if automation else [],
            "revision": result.get("revision"),
        }
    )
    return report


def ingest_python(value: Any, *, dry_run: bool = False, root_name: str | None = None) -> dict[str, Any]:
    """Ingest a Python value (dict/list/scalar) — the native programmatic path.

    Python objects are first projected to plain values (``repr`` fallback for
    non-JSON types) so objects and their dict representations normalize
    identically.
    """
    def project(node: Any) -> Any:
        if isinstance(node, dict):
            return {str(k): project(v) for k, v in node.items()}
        if isinstance(node, (list, tuple, set)):
            return [project(v) for v in node]
        if isinstance(node, (str, int, float, bool)) or node is None:
            return node
        return repr(node)

    projected = project(value)
    if isinstance(projected, (dict, list)):
        # Single-key mappings unwrap to their value, matching parse_json so a
        # python dict and its JSON serialization normalize identically.
        if isinstance(projected, dict) and len(projected) == 1:
            only_key, only_val = next(iter(projected.items()))
            root = _value_node(_clean_key(str(only_key)), only_val,
                               type_hint=_cap(_singular(str(only_key))))
        else:
            root = _value_node(root_name or "Source", projected)
        cfg = aconfig.get_config()
        canonical = normalize(root, cfg, root_name=root_name)
        if dry_run:
            return {
                "ok": True,
                "format": "python",
                "dry_run": True,
                "canonical": {"entities": len(canonical["entities"]), "relationships": len(canonical["relationships"])},
                "entities": [{"id": e["id"], "name": e["name"], "type": e["type"], "state": e["state"]} for e in canonical["entities"]],
                "relationships": [{"type": r["type"], "source": r["source_id"], "target": r["target_id"]} for r in canonical["relationships"]],
                "unresolved_references": canonical["unresolved"],
                "created": {"entities": 0, "relationships": 0},
                "skipped": [],
                "conflicts": [],
                "automation": [],
            }
        existing_entities = {e["id"]: e for e in db.table_rows("entities")}
        ops, skipped, conflicts = compile_operations(canonical, existing_entities)
        result = engine.apply_operations(ops)
        report: dict[str, Any] = {
            "ok": bool(result.get("ok")),
            "format": "python",
            "dry_run": False,
            "canonical": {"entities": len(canonical["entities"]), "relationships": len(canonical["relationships"])},
            "entities": [
                {
                    "id": e["id"],
                    "name": e["name"],
                    "type": e["type"],
                    "state": e["state"],
                    "purpose": e["purpose"],
                    "metadata": e["metadata"],
                }
                for e in canonical["entities"]
            ],
            "relationships": [{"type": r["type"], "source": r["source_id"], "target": r["target_id"]} for r in canonical["relationships"]],
            "unresolved_references": canonical["unresolved"],
        }
        if result.get("ok"):
            automation = [r for r in result.get("results", []) if r.get("id") == "automation"]
            report["created"] = {
                "entities": sum(1 for r in result.get("results", []) if r.get("entity_id")),
                "relationships": sum(1 for r in result.get("results", []) if r.get("relationship_id")),
            }
            report["skipped"] = skipped
            report["conflicts"] = conflicts
            report["automation"] = automation[0].get("fired") if automation else []
            report["revision"] = result.get("revision")
        else:
            report["error"] = result.get("error")
            report["created"] = {"entities": 0, "relationships": 0}
            report["skipped"] = skipped
            report["conflicts"] = conflicts
            report["automation"] = []
        return report
    return ingest(repr(projected), "text", dry_run=dry_run, root_name=root_name)
