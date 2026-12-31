# Dependency Governance

This directory contains the dependency governance records for the current release.

- `dependency-inventory.json` mirrors the exact third-party packages in `uv.lock`.
- `licenses/` is reserved for required third-party license texts and bundled notices.
- `sbom/` contains the generated CycloneDX 1.6 inventory for the exact lock.

Run the governance check after a dependency or notice change:

```bash
uv run python -m tools.check_dependency_governance
uv run python -m tools.generate_sbom
```

The checker currently verifies:

- every locked third-party package is represented exactly in the inventory;
- runtime dependencies in `pyproject.toml` use an exact `==` pin and match the lock;
- direct dependencies have an exact version record in `THIRD_PARTY_NOTICES.md`;
- approved runtime records reference copied license or notice files from the exact installed
  artifacts.

Regenerate the exact dependency license bundle before approving a dependency change:

```bash
uv run python -m tools.sync_dependency_licenses
```

The release workflow additionally runs `tools.check_release_readiness`. It refuses publication
until:

- the inventory status is `release-approved`;
- every locked dependency has `status: approved` and `artifact_review: verified`;
- the definitive project license and attribution files are present; and
- `THIRD_PARTY_NOTICES.md` no longer states that reviews or notices are pending.

An explicitly created and pushed valid version tag is the release approval. Invalid version tags
are rejected by the release-readiness gate.
