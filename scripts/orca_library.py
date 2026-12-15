#!/usr/bin/env python3
"""Write web/orca_library.json: the OrcaSlicer filament profiles any printer
can inherit from (OrcaFilamentLibrary, instantiable, no printer list), so the
Orca export of the web page can inherit from a brand's own profile.

    python3 scripts/orca_library.py <OrcaSlicer checkout> <tag> > web/orca_library.json

Reads JSON only, from <checkout>/resources/profiles/OrcaFilamentLibrary.
"""
import json
import os
import sys


def main():
    root, tag = sys.argv[1], sys.argv[2]
    base = os.path.join(root, "resources", "profiles")
    index = json.load(open(os.path.join(base, "OrcaFilamentLibrary.json"), encoding="utf-8"))
    names = []
    for entry in index["filament_list"]:
        path = os.path.join(base, "OrcaFilamentLibrary", entry["sub_path"])
        try:
            d = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (d.get("instantiation") == "true" and not d.get("compatible_printers")
                and str(d.get("name", "")).endswith(" @System")):
            names.append(d["name"])
    json.dump({"orcaslicer": tag, "library": index.get("version"), "names": sorted(set(names))},
              sys.stdout, indent=0, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
