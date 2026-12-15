#!/usr/bin/env python3
"""Generate src/localseodata/_endpoints.py from spec/openapi.json.

The spec is the one the API serves at https://localseodata.com/openapi.json.

    python scripts/generate.py          # rewrite src/localseodata/_endpoints.py
    python scripts/generate.py --check  # fail if it is stale

The output is committed so it can be read and reviewed like hand-written code.
"""
from __future__ import annotations

import json
import keyword
import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "spec" / "openapi.json").read_text(encoding="utf-8"))
OUT = ROOT / "src" / "localseodata" / "_endpoints.py"

# operationId -> SDK method name. Defaults to the operationId; these match the MCP tool names.
RENAMES = {
    "reviews": "google_reviews",
    "maps_serp": "maps",
    "keywords_overview": "keyword_overview",
    "keywords_related": "related_keywords",
    "backlinks_summary": "backlink_summary",
    "backlinks_gap": "backlink_gap",
    "locations_search": "location_search",
}

# Endpoints that start an async job: the status path, the wait helper's name, and
# whether the submit method waits for the result by default.
JOBS = {
    "geogrid_scan": ("/v1/geogrid/status/", "geogrid", True),
    "local_audit": ("/v1/audit/local/status/", "local_audit", True),
    "ai_sample": ("/v1/ai/sample/status/", "ai_sample", False),
    "ai_citation_gap": ("/v1/ai/citation-gap/status/", "ai_citation_gap", False),
    "citation_audit": ("/v1/audit/citation/status/", "citation_audit", False),
    "citation_consistency": ("/v1/audit/citation/status/", None, False),
}

# Parameter types narrower than the spec's.
TYPE_OVERRIDES = {
    "geogrid_scan.grid_size": "GridSize",
    "geogrid_scan.center": "Mapping[str, float]",
    'geogrid_scan.zoom': 'Union[Literal["auto"], int]',
    "multi_platform_reviews.platforms": "Sequence[ReviewPlatform]",
}

# SDK notes appended to a method's description.
NOTES = {
    "local_authority": (
        "With ``citations`` on, a fresh directory check can take up to 90 seconds. The client's "
        "default 120-second timeout covers it; if you lower ``timeout``, pass "
        "``request_options={\"timeout\": 120}`` here or ``citations=False``."
    ),
}


def py_type(schema: dict) -> str:
    if not isinstance(schema, dict):
        return "Any"
    if "anyOf" in schema:
        return "Union[" + ", ".join(py_type(s) for s in schema["anyOf"]) + "]"
    t = schema.get("type")
    if t == "string":
        return "str"
    if t == "integer":
        return "int"
    if t == "number":
        return "float"
    if t == "boolean":
        return "bool"
    if t == "array":
        return f"Sequence[{py_type(schema['items'])}]" if "items" in schema else "Sequence[Any]"
    if t == "object":
        return "Mapping[str, Any]"
    return "Any"


def pyname(name: str) -> str:
    return name + "_" if keyword.iskeyword(name) else name


def pascal(name: str) -> str:
    return "".join(p.capitalize() for p in name.split("_"))


def wrap(text: str, indent: str, width: int = 96) -> list:
    out = []
    for para in text.split("\n"):
        if not para.strip():
            out.append("")
            continue
        sub = "  " if para.lstrip().startswith("- ") else ""
        out.extend(textwrap.wrap(para, width=width - len(indent), subsequent_indent=sub, break_on_hyphens=False, break_long_words=False) or [""])
    return out


def docstring(lines: list, indent: str) -> str:
    text = "\n".join(lines).replace("\\", "\\\\").replace('"""', '\\"\\"\\"').rstrip()
    body = []
    for l in text.split("\n"):
        body.append(indent + l if l else "")
    return f'{indent}"""' + "\n".join(body).lstrip() + f"\n{indent}" + '"""\n'


def collect():
    ops = []
    for path, methods in SPEC["paths"].items():
        for method, op in methods.items():
            ops.append((path, method.upper(), op))
    return ops


def fields_of(op: dict) -> list:
    fields = []
    body = (((op.get("requestBody") or {}).get("content") or {}).get("application/json") or {}).get("schema")
    if body:
        req = set(body.get("required", []))
        for n, s in body.get("properties", {}).items():
            fields.append({"name": n, "schema": s, "required": n in req, "description": s.get("description", "")})
    for p in op.get("parameters", []):
        if p["in"] == "query":
            fields.append({"name": p["name"], "schema": p.get("schema", {}), "required": bool(p.get("required")), "description": p.get("description", "")})
    return fields


def generate() -> str:
    typed_dicts = []
    sync_methods = []
    async_methods = []
    index = []

    for path, method, op in collect():
        op_id = op["operationId"]
        name = RENAMES.get(op_id, op_id)
        path_params = [p["name"] for p in op.get("parameters", []) if p["in"] == "path"]
        fields = fields_of(op)

        flat, nested = [], {}
        for f in fields:
            if "." in f["name"]:
                parent, child = f["name"].split(".", 1)
                nested.setdefault(parent, []).append({**f, "name": child})
            else:
                flat.append(f)

        # Nested parameter groups become TypedDicts.
        nested_types = {}
        for parent, subs in nested.items():
            td = f"{pascal(name)}{pascal(parent)}"
            nested_types[parent] = (td, any(s["required"] for s in subs))
            req = [s for s in subs if s["required"]]
            opt = [s for s in subs if not s["required"]]
            src = ""
            if req:
                src += f"class _{td}Required(TypedDict):\n"
                for s in req:
                    src += f"    {s['name']}: {py_type(s['schema'])}\n"
                src += "\n\n"
            src += f"class {td}({'_' + td + 'Required' if req else 'TypedDict'}, total=False):\n"
            src += docstring([f"``{parent}`` for :meth:`Client.{name}`.", ""] + [f"- ``{s['name']}``{' (required)' if s['required'] else ''}: {s['description']}" for s in subs], "    ")
            for s in opt:
                src += f"    {s['name']}: {py_type(s['schema'])}\n"
            typed_dicts.append(src)

        params = []  # (sig, wire_name, py_name, required, type, description)
        for f in flat:
            t = TYPE_OVERRIDES.get(f"{op_id}.{f['name']}", py_type(f["schema"]))
            params.append((f["name"], pyname(f["name"]), f["required"], t, f["description"]))
        for parent, (td, required) in nested_types.items():
            params.append((parent, pyname(parent), required, td, f"See :class:`{td}`."))

        job = JOBS.get(op_id)
        sig = ["self"]
        for p in path_params:
            sig.append(f"{p}: str")
        sig.append("*")
        for wire, py, required, t, _ in params:
            if required:
                sig.append(f"{py}: {t}")
        for wire, py, required, t, _ in params:
            if not required:
                sig.append(f"{py}: Optional[{t}] = None")
        if job:
            sig.append(f"wait: bool = {job[2]}")
            sig.append("poll_interval: Optional[float] = None")
            sig.append("wait_timeout: Optional[float] = None")
        sig.append("request_options: Optional[RequestOptions] = None")
        if fields:
            sig.append("**extra: Any")

        desc = op.get("description", "")
        docs_url = re.sub(r"\?.*$", "", (op.get("externalDocs") or {}).get("url", ""))
        lines = [op["summary"] + ".", ""] + wrap(desc, "        ")
        if op_id in NOTES:
            lines += [""] + wrap(NOTES[op_id], "        ")
        if params:
            lines += ["", "Args:"]
            for p in path_params:
                lines.append(f"    {p}: The id from the submit call.")
            for wire, py, required, t, d in params:
                lines += ["    " + l if i == 0 else "        " + l for i, l in enumerate(wrap(f"{py}: {d}", "            "))]
            if job:
                lines.append("    wait: Poll the free status endpoint until the job finishes and return its result" + (" (the default)." if job[2] else "."))
                lines.append("    poll_interval: Seconds between polls (default: the client's ``poll_interval``).")
                lines.append("    wait_timeout: Seconds to wait before raising :class:`JobTimeoutError`.")
            lines.append("    request_options: Per-call ``timeout``, ``max_retries`` and ``headers``.")
            lines.append("    **extra: Parameters not in this SDK version, sent as given.")
        elif path_params:
            lines += ["", "Args:"] + [f"    {p}: The id." for p in path_params]
        data_props = (
            ((((op.get("responses") or {}).get("200") or {}).get("content") or {}).get("application/json") or {})
            .get("schema", {}).get("allOf", [{}, {}])[1].get("properties", {}).get("data", {}).get("properties", {})
        )
        lines += ["", "Returns:", "    The response's ``data``." + (" Documented fields:" if data_props else "")]
        for f, s in data_props.items():
            lines += ["    " + l if i == 0 else "      " + l for i, l in enumerate(wrap(f"- ``{f}``: {s.get('description', '')}", "        "))]
        if job and job[1]:
            lines += ["", f"Use :meth:`wait_for_{job[1]}` to collect a job later."]
        lines += ["", f"``{method} {path}``"]
        if docs_url:
            lines.append(f"Docs: {docs_url}")

        if path_params:
            path_expr = "f" + json.dumps(re.sub(r"\{(\w+)\}", lambda m: "{_seg(" + m.group(1) + ")}", path))
        else:
            path_expr = json.dumps(path)
        where = "query" if method == "GET" else "body"
        if fields:
            entries = ", ".join(f"{json.dumps(wire)}: {py}" for wire, py, _, _, _ in params)
            payload = f"{where}=_params({{{entries}}}, extra)"
        else:
            payload = None

        def body(is_async: bool) -> str:
            aw = "await " if is_async else ""
            if job:
                args = [json.dumps(method), path_expr] + ([payload] if payload else []) + [
                    f"status_path={json.dumps(job[0])}", "wait=wait", "poll_interval=poll_interval", "wait_timeout=wait_timeout", "request_options=request_options"]
                return f"return {aw}self._submit_job({', '.join(args)})"
            args = [json.dumps(method), path_expr] + ([payload] if payload else []) + ["request_options=request_options"]
            return f"return {aw}self._call({', '.join(args)})"

        sig_src = ",\n        ".join(sig)
        for target, is_async in ((sync_methods, False), (async_methods, True)):
            d = "async def" if is_async else "def"
            target.append(
                f"    {d} {name}(\n        {sig_src},\n    ) -> ApiData:\n" + docstring(lines, "        ") + f"        {body(is_async)}\n"
            )
            if job and job[1]:
                wlines = [
                    f"Wait for a job started by :meth:`{name}` and return its result.",
                    "",
                    f"Polls ``GET {job[0]}{{job_id}}`` (free) until the job is ``complete``. Raises",
                    ":class:`JobFailedError` if it fails and :class:`JobTimeoutError` if it is still",
                    "running after ``wait_timeout`` seconds (the job keeps running server-side).",
                    "",
                    "Args:",
                    "    job: The job dict returned by the submit call, or its ``job_id``.",
                ]
                aw = "await " if is_async else ""
                target.append(
                    f"    {d} wait_for_{job[1]}(\n        self,\n        job: Union[str, Mapping[str, Any]],\n        *,\n        poll_interval: Optional[float] = None,\n        wait_timeout: Optional[float] = None,\n        request_options: Optional[RequestOptions] = None,\n    ) -> ApiData:\n"
                    + docstring(wlines, "        ")
                    + f"        return {aw}self._wait_for_job({json.dumps(job[0])}, job, poll_interval=poll_interval, wait_timeout=wait_timeout, request_options=request_options)\n"
                )
        index.append((name, method, path))

    head = '''# AUTO-GENERATED by scripts/generate.py from spec/openapi.json. Do not edit by hand:
# change the spec or the generator and run `python scripts/generate.py`.
# fmt: off
"""One method per REST endpoint, for :class:`Client` (sync) and :class:`AsyncClient`."""
from __future__ import annotations

from typing import Any, Dict, Literal, Mapping, Optional, Sequence, Tuple, TypedDict, Union
from urllib.parse import quote

from ._base import AsyncTransport, SyncTransport
from ._types import ApiData, RequestOptions

GridSize = Literal["3x3", "5x5", "7x7", "9x9", "11x11", "13x13", "15x15", "17x17", "19x19", "21x21", "23x23", "25x25"]
"""Geogrid sizes: any odd square from 3x3 to 25x25."""

ReviewPlatform = Literal["google", "bing", "apple"]
"""Platforms :meth:`Client.multi_platform_reviews` reads."""


def _params(values: Dict[str, Any], extra: Mapping[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in values.items() if v is not None}
    out.update(extra)
    return out


def _seg(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise TypeError("Expected a non-empty id")
    return quote(value, safe="")


'''
    out = head
    out += "\n\n".join(typed_dicts) + "\n\n"
    out += "class SyncEndpoints(SyncTransport):\n    \"\"\"Endpoint methods of :class:`localseodata.Client`.\"\"\"\n\n"
    out += "\n".join(sync_methods)
    out += "\n\nclass AsyncEndpoints(AsyncTransport):\n    \"\"\"Endpoint methods of :class:`localseodata.AsyncClient`.\"\"\"\n\n"
    out += "\n".join(async_methods)
    out += "\n\n#: Every generated method and the endpoint it calls.\nENDPOINTS: Tuple[Tuple[str, str, str], ...] = (\n"
    out += "".join(f"    ({json.dumps(n)}, {json.dumps(m)}, {json.dumps(p)}),\n" for n, m, p in index)
    out += ")\n"
    return out


def main() -> int:
    out = generate()
    if "--check" in sys.argv:
        if OUT.read_text(encoding="utf-8") != out:
            print("src/localseodata/_endpoints.py is out of date: run `python scripts/generate.py`.", file=sys.stderr)
            return 1
        print("src/localseodata/_endpoints.py is up to date.")
        return 0
    OUT.write_text(out, encoding="utf-8")
    print(f"Wrote {OUT} ({out.count('    def ') // 1} sync+async methods incl. wait helpers)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
