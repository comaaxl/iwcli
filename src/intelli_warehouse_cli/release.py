"""Release archive assembly and checksums."""

from __future__ import annotations

import hashlib
import tarfile
import zipfile
from pathlib import Path


def build_release_archive(
    *,
    binary: Path,
    readme: Path,
    version: str,
    target: str,
    output_dir: Path,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    bundle_name = f"iwcli-{version}-{target}"
    if target.startswith("windows-"):
        archive = output_dir / f"{bundle_name}.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(binary, f"{bundle_name}/{binary.name}")
            bundle.write(readme, f"{bundle_name}/README.md")
    else:
        archive = output_dir / f"{bundle_name}.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.add(binary, arcname=f"{bundle_name}/{binary.name}")
            bundle.add(readme, arcname=f"{bundle_name}/README.md")

    checksums = output_dir / "SHA256SUMS"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksums.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return archive, checksums
