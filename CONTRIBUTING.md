# Development, Pull Request & Release Workflow Guide

This repository uses a clean **GitFlow + Automated UAT Pre-release -> Production Release** workflow so `main` stays uncluttered while every feature PR and version release is tracked automatically.

---

## 1. Branch Strategy

| Branch | Purpose |
| :--- | :--- |
| **`main`** | **Protected production branch.** Direct pushes & force-pushes are blocked for everyone; updates must arrive via Pull Request with passing CI checks (`Syntax, Unit Tests & Profile Validation (Windows)`). |
| **`development`** | Active integration branch where all feature/bugfix PRs are merged first. |
| **`feat/*`, `fix/*`, `docs/*`** | Short-lived branches created from `development` for individual changes. |

> **Optional Reviewer Rule:** Currently `required_approving_review_count` is `0` so a solo maintainer (1–2 person team) can merge PRs after CI passes. When collaborating with a team, raise `required_approving_review_count` to `1` in **Settings -> Rules -> Rulesets**.

---

## 2. Adding New Features via Pull Request

1. Branch off `development`:
   ```bash
   git checkout development && git pull
   git checkout -b feat/my-new-feature
   ```
2. Use **Conventional Commit PR titles** so the Release Notes workflow categorizes your PR automatically:
   - `feat: ...` -> **Features**
   - `fix: ...` -> **Bug Fixes**
   - `perf: ...` / `refactor: ...` -> **Improvements & CI**
   - `docs: ...` -> **Documentation**
3. Open a Pull Request into **`development`**.
   - GitHub Actions (`CI Checks`) automatically runs syntax checks, JSON validation, and unit tests.
4. Merge the PR into **`development`**.

---

## 3. Releasing a New Version (UAT Pre-release -> Production Release)

Whenever `development` has accumulated one or more feature/fix PRs ready for release:

1. **Open a Release PR**: `development` -> `main` (titled e.g. `release: v2.1.0 - Feature Summary`) and merge using a **merge commit** (recommended so commit-to-PR discovery tracks every feature PR merged into `development`).
2. **Create a UAT Pre-release**:
   - Either push a tag ending in `-uat.1` (e.g. `git tag v2.1.0-uat.1 && git push origin v2.1.0-uat.1`), **OR**
   - Go to **Actions -> Release & Build Windows Package -> Run workflow**, enter `v2.1.0-uat.1` and choose **`uat-prerelease`**.
   - GitHub Actions automatically:
     - Discovers **every PR** merged into `development` & `main` since the previous release and groups them in the Pre-release description with a UAT checklist.
     - Builds the standalone Windows `.exe` via PyInstaller and the portable `.zip` package.
     - Publishes the **Pre-release** under **Releases**.
3. **Promote to Production Release**:
   - After UAT verification passes, push tag `v2.1.0` (or run the workflow with `production-release`).
   - GitHub Actions compiles the final `.exe` & `.zip` and creates the **Production Release** summarizing **all PRs** since the previous stable release!
