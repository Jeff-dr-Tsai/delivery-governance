"""Produce a candidate protected-file list. This does not adopt a spec baseline."""
from pathlib import Path
import json
from verify import source_inventory

ROOT = Path(__file__).resolve().parents[1]
# Protect the complete source artifact, including transitive definitions, root
# modules, scripts and documentation. Generated reports/toolchains are excluded
# by the same inventory rules used by final acceptance.
fixed = set(source_inventory(ROOT)["files"])
fixed.add("verification/protected-files.json")
target = ROOT / "verification/protected-files.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps({"schemaVersion": "delivery-governance/protected-files/0.3", "files": sorted(fixed),
    "note": "Candidate list. Its hash and all listed files must be independently adopted outside the candidate."}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"status": "PROPOSED", "files": len(fixed)}))
