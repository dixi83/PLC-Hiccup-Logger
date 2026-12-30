# Third-Party Notices

This file must be kept in the source repository and included in application releases. Complete and verify every entry against the exact dependency version shipped.

The entries below are initial candidates only; they are not a declaration that these exact versions have already been selected or installed.

| Component | Version shipped | Author/maintainer | License | Source | License/notice location | Review status |
|---|---|---|---|---|---|---|
| python-snap7 | TBD | Upstream project maintainers | Verify exact release; current upstream metadata indicates MIT | https://github.com/gijzelaerr/python-snap7 | https://github.com/gijzelaerr/python-snap7/blob/master/LICENSE | Pending version selection |
| s7commplus | TBD | Gijs Molenaar / upstream contributors | PyPI metadata indicates MIT; also preserve upstream notice for bundled LGPL-3.0-derived zlib preset dictionaries | https://github.com/gijzelaerr/s7commplus-python | https://github.com/gijzelaerr/s7commplus-python | Pending version selection and notice review |
| FastAPI | TBD | FastAPI contributors | Verify exact release | https://github.com/fastapi/fastapi | Upstream repository | Not yet selected |
| PostgreSQL | TBD | PostgreSQL Global Development Group | PostgreSQL License | https://www.postgresql.org/ | https://www.postgresql.org/about/licence/ | Not yet selected |
| Chart.js | TBD | Chart.js contributors | Verify exact release | https://github.com/chartjs/Chart.js | Upstream repository | Not yet selected |

The following are development-only tools. They are locked for reproducible contributor workflows
but are not runtime or release dependencies:

| Component | Locked version | Author/maintainer | License | Source | License/notice location | Review status |
|---|---|---|---|---|---|---|
| uv | 0.14.0 | Astral and contributors | MIT OR Apache-2.0 | https://github.com/astral-sh/uv | https://github.com/astral-sh/uv | PyPI metadata reviewed |
| mypy | 1.20.2 | mypy contributors | MIT | https://github.com/python/mypy | https://github.com/python/mypy/blob/master/LICENSE | PyPI metadata reviewed |
| pytest | 8.4.2 | pytest contributors | MIT | https://github.com/pytest-dev/pytest | https://github.com/pytest-dev/pytest/blob/main/LICENSE | PyPI metadata reviewed |
| Ruff | 0.17.8 | Astral and contributors | MIT | https://github.com/astral-sh/ruff | https://github.com/astral-sh/ruff/blob/main/LICENSE | PyPI metadata reviewed |

The transitive development dependencies and their exact locked versions are inventoried in
`compliance/dependency-inventory.json`. Their full license notices remain pending; the Phase 1
baseline must not be interpreted as completed release or legal approval.

## Release maintenance checklist

- [ ] List every direct runtime dependency.
- [ ] Include transitive dependencies in an SBOM or equivalent inventory.
- [ ] Record the exact shipped version of each component.
- [ ] Verify the actual license file for each pinned version.
- [ ] Copy required license texts/notices into the release bundle.
- [ ] Preserve author/copyright statements and source links.
- [ ] Review bundled third-party assets and fonts separately.
- [ ] Update this file after every dependency change.
