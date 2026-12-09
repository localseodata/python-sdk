#!/usr/bin/env python3
"""Download the current OpenAPI spec into spec/openapi.json. Run scripts/generate.py afterwards."""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

url = os.environ.get("LOCALSEODATA_SPEC_URL", "https://localseodata.com/openapi.json")
response = httpx.get(url, follow_redirects=True, timeout=30)
response.raise_for_status()
spec = response.json()
out = Path(__file__).resolve().parent.parent / "spec" / "openapi.json"
out.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"Wrote {out} ({len(spec['paths'])} paths)")
