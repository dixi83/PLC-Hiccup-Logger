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

## Release maintenance checklist

- [ ] List every direct runtime dependency.
- [ ] Include transitive dependencies in an SBOM or equivalent inventory.
- [ ] Record the exact shipped version of each component.
- [ ] Verify the actual license file for each pinned version.
- [ ] Copy required license texts/notices into the release bundle.
- [ ] Preserve author/copyright statements and source links.
- [ ] Review bundled third-party assets and fonts separately.
- [ ] Update this file after every dependency change.
