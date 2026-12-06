# 手工发布检查清单

- 确认源码只在公开 GitHub 独立仓库 `https://github.com/comaaxl/iwcli` 维护。
- 如需向内部环境分发，将发布产物上传到指定的 GitLab 私有制品项目；不上传第二份 CLI 源码。
- 更新 `pyproject.toml` 和 `version.py` 中的 CLI 版本。
- 运行 CLI 测试、ruff 和 mypy。
- 在匹配的平台 runner 上构建 wheel 和全部平台二进制。
- 创建包含二进制、README 和两份中文手册的 `.tar.gz` 或 `.zip` 压缩包。
- 为最终压缩包和 wheel 生成 SHA-256 校验和。
- 将 wheel 传给 `package_release.py --wheel`，让 `SHA256SUMS` 覆盖全部产物。
- 用 `install.sh` 或 `install.ps1` 安装产物，并冒烟测试 `iwcli --version`。
- 填充 `manifest.example.json`，重命名为正式发布 manifest，并核对每个 checksum。
- 将 wheel、平台压缩包、安装脚本、README、中文手册、checksums 和 manifest 上传到指定的 GitLab 私有分发项目。
- 不上传或在 GitLab 维护第二份 CLI 源码。
