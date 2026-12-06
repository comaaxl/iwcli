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
    extra_artifacts: tuple[Path, ...] = (),
    manuals: tuple[Path, ...] = (),
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    bundle_name = f"iwcli-{version}-{target}"
    if target.startswith("windows-"):
        archive = output_dir / f"{bundle_name}.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(binary, f"{bundle_name}/{binary.name}")
            bundle.write(readme, f"{bundle_name}/README.md")
            for manual in manuals:
                bundle.write(manual, f"{bundle_name}/docs/{manual.name}")
    else:
        archive = output_dir / f"{bundle_name}.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.add(binary, arcname=f"{bundle_name}/{binary.name}")
            bundle.add(readme, arcname=f"{bundle_name}/README.md")
            for manual in manuals:
                bundle.add(manual, arcname=f"{bundle_name}/docs/{manual.name}")

    checksums = output_dir / "SHA256SUMS"
    _update_checksums(checksums, (archive, *extra_artifacts))
    return archive, checksums


def _update_checksums(path: Path, artifacts: tuple[Path, ...]) -> None:
    entries: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            digest, separator, name = line.partition("  ")
            if separator and digest and name:
                entries[name.removeprefix("*")] = digest
    for artifact in artifacts:
        entries[artifact.name] = hashlib.sha256(artifact.read_bytes()).hexdigest()
    path.write_text(
        "".join(f"{digest}  {name}\n" for name, digest in sorted(entries.items())),
        encoding="utf-8",
    )
