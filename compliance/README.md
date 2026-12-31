# Dependency Governance Placeholders

This directory establishes the Phase 1 governance baseline. It is not a release-ready SBOM or a
completed legal approval.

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
- inventory records distinguish metadata review from the artifact/legal review still pending for
  task 22.

The checker does not establish package ownership, maintenance status, license compatibility, or
platform support. Those primary-source reviews remain mandatory before adding or upgrading a
dependency.

The release workflow additionally runs `tools.check_release_readiness`. It refuses publication
until:

- `S7_LOGGER_RELEASE_APPROVAL` is explicitly `true`;
- the inventory status is `release-approved`;
- every runtime dependency has `status: approved` and `artifact_review: verified`;
- the application license no longer contains draft placeholders; and
- `THIRD_PARTY_NOTICES.md` no longer states that reviews or notices are pending.
