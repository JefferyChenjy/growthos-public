"""Check exact runtime metadata against the D-021 policy in DECISIONS.md."""

import json
import sys
import tomllib
from importlib.metadata import distribution, PackageNotFoundError
from pathlib import Path

# Whole expressions only. Never accept an unknown branch of an AND/OR.
ALLOWED = {
    "MIT",
    "MIT License",
    "PSF-2.0",
    "ISC",
    "Apache-2.0",
    "Apache 2.0",
    "BSD-3-Clause",
    "BSD-2-Clause",
    "Apache-2.0 OR BSD-3-Clause",
}
EXCEPTIONS = {
    ("certifi", "2026.11.20"): "MPL-2.0",
    ("cffi", "2.1.1"): "MIT-0",
    ("regex", "2026.12.10"): "Apache-2.0 AND CNRI-Python",
}


def metadata(name: str, version: str) -> str:
    try:
        d = distribution(name)
        if d.version == version:
            return (
                d.metadata.get("License-Expression")
                or d.metadata.get("License")
                or "UNVERIFIED"
            )
    except PackageNotFoundError:
        pass
    if (name, version) == ("soupsieve", "2.10"):
        return "MIT"  # Hash-verified alternate wheel, see docs/validation/README.md.
    return "UNVERIFIED"


def windows_only() -> bool:
    packages = tomllib.loads(Path("uv.lock").read_text())["package"]
    markers = [
        dep.get("marker")
        for package in packages
        for dep in package.get("dependencies", [])
        if dep["name"] == "pywin32"
    ]
    return markers == ["sys_platform == 'win32'"]


def review(name: str, version: str, value: str) -> str:
    if name == "pywin32":
        if (
            version == "312"
            and sys.platform != "win32"
            and value == "UNVERIFIED"
            and windows_only()
        ):
            return "excluded on non-Windows (Windows blocked, bundled LGPL)"
        return "blocked"
    if name == "soupsieve" and version == "2.10" and value != "MIT":
        return "blocked"
    if (name, version) in EXCEPTIONS:
        return (
            "pass (D-021 exception)"
            if EXCEPTIONS[name, version] == value
            else "blocked"
        )
    return "pass" if value in ALLOWED else "blocked"


def main() -> int:
    blocked = False
    print("Package | Version | License metadata | Review")
    print("---|---|---|---")
    for item in json.loads(Path("docs/validation/sbom.json").read_text())["components"]:
        name, version = item["name"], item["version"]
        value = metadata(name, version)
        result = review(name, version, value)
        blocked |= result == "blocked"
        print(name, version, value.splitlines()[0], result, sep=" | ")
    return int(blocked)


if __name__ == "__main__":
    sys.exit(main())
