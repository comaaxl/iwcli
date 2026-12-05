# Manual Release Checklist

- Confirm the source remains on GitHub; GitLab hosts only release artifacts.
- Update the CLI version in `pyproject.toml` and `version.py`.
- Run CLI tests, ruff, and mypy.
- Build the wheel and every supported platform binary on a matching runner.
- Create `.tar.gz` or `.zip` archives containing the binary and README.
- Generate SHA-256 checksums from the final archives and wheel.
- Pass the wheel to `package_release.py --wheel` so `SHA256SUMS` aggregates every artifact.
- Install the artifacts with `install.sh` or `install.ps1` and smoke-test `iwcli version`.
- Populate `manifest.example.json`, rename it to the release manifest, and verify every checksum.
- Upload the wheel, platform archives, installers, README, checksums, and manifest to the private GitLab distribution project.
- Do not upload or mirror the CLI source repository to GitLab.
