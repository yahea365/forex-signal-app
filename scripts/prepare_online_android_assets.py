#!/usr/bin/env python3
"""Package the hosted Elia Trade UI with an explicit HTTPS API origin."""
import argparse
import json
import shutil
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def prepare(api_url: str, root: Path = ROOT):
    parsed = urlsplit(api_url.strip())
    try:
        _ = parsed.port
    except ValueError:
        raise SystemExit("API URL has an invalid port")
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise SystemExit("FX_NATIVE_API_BASE_URL must be an HTTPS origin only")
    host = parsed.hostname.encode("idna").decode("ascii").lower()
    origin = f"https://{host}" + (f":{parsed.port}" if parsed.port else "")
    source = root / "app" / "static"
    target = root / "android-offline-shell" / "app" / "src" / "main" / "assets" / "www"
    if not (source / "index.html").is_file() or not (source / "api-base.js").is_file():
        raise SystemExit("Web app source is incomplete")
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    shutil.copy2(source / "index.html", target / "index.html")
    (target / "static").mkdir(exist_ok=True)
    for item in source.iterdir():
        if item.is_file() and item.name not in ("index.html", "manifest.webmanifest", "sw.js"):
            shutil.copy2(item, target / "static" / item.name)
    for name in ("manifest.webmanifest", "sw.js"):
        if (source / name).is_file():
            shutil.copy2(source / name, target / name)

    # Real newline characters are required: a literal backslash-n would keep
    # the runtime assignment inside the preceding JavaScript line comment.
    runtime = ("/* Generated public API origin; no credentials. */\n"
               "(function(root){'use strict';root.FX_RUNTIME_CONFIG=Object.freeze("
               + json.dumps({"apiBaseUrl": origin}, separators=(",", ":"))
               + ");})(typeof window!=='undefined'?window:globalThis);\n")
    runtime_path = target / "static" / "runtime-config.js"
    runtime_path.write_text(runtime, encoding="utf-8")
    generated = runtime_path.read_text(encoding="utf-8")
    if "*/\n(function(root)" not in generated or generated.endswith("\\n"):
        raise SystemExit("Generated runtime JavaScript is not newline-delimited")
    config = json.loads(generated.split("Object.freeze(", 1)[1].split(")", 1)[0])
    if config["apiBaseUrl"] != origin:
        raise SystemExit("Runtime API origin verification failed")
    return {"ok": True, "api_origin": origin, "web_files": sum(1 for p in target.rglob("*") if p.is_file())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.api_url), ensure_ascii=False))
