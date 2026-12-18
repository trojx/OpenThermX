"""Bind the completed editable design and its checks to exact file hashes."""
import hashlib
import json
from pathlib import Path

from check_handoff import main as check_handoff

P = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    checks = json.loads((P / "checks/consistency.json").read_text())
    assert checks["status"] == "PASS"
    assert checks["native_archive_sha256"] == digest(P / "嘉立创EDA/OTGateway-V5.epro2")
    state = json.loads((P / "design-state.json").read_text())
    state["input_sha256"] = {name: digest(P / name) for name in state["input_sha256"]}
    (P / "design-state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
    check_handoff()
    paths = [p for p in P.iterdir() if p.is_file()]
    for directory in ["tools", "V5.pretty", "design", "preview", "嘉立创EDA", "checks"]:
        paths.extend(p for p in (P / directory).rglob("*") if p.is_file())
    excluded = {"checks/artifact-sha256.json"}
    files = {}
    for path in sorted(paths):
        name = path.relative_to(P).as_posix()
        if (name in excluded or "__pycache__" in path.parts
                or name.startswith("checks/native/runtime/")):
            continue
        files[name] = digest(path)
    result = {
        "scope": "editable deliverables, current inputs/generators and verification records",
        "history_and_research": "separate original input/protected manifests; not included here",
        "native_runtime_cache_included": False,
        "manifest_self_included": False,
        "files": files,
    }
    (P / "checks/artifact-sha256.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    assert all(digest(P / name) == sha for name, sha in files.items())
    print(f"{len(files)} current files hashed; package and evidence bindings PASS")


if __name__ == "__main__":
    main()
