# mori-brow

A personal Chromium build for Windows on x64 and arm64, built entirely on GitHub Actions. The planned addition is a fixed memory budget for background tabs, decided by a small Rust module.

**Status:** phase 1. Stock Chromium builds and passes its smoke test on both architectures; feature checks are next.

There are no downloads. Builds are for personal use and every uploaded build file is encrypted.

- [Specification](docs/spec.md)
- [Build settings](gn/common.gn)
- [Build script](scripts/build.py): splits one Chromium build across several 6-hour jobs

Chromium is a project of The Chromium Authors. mori-brow is not affiliated with Google. The staged build approach was informed by [ungoogled-chromium-windows](https://github.com/ungoogled-software/ungoogled-chromium-windows).
