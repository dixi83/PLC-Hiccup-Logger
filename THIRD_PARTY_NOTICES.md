# Third-Party Notices

This file must be kept in the source repository and included in application releases. Complete and verify every entry against the exact dependency version shipped.

The entries below are initial candidates only; they are not a declaration that these exact versions have already been selected or installed.

| Component | Version shipped | Author/maintainer | License | Source | License/notice location | Review status |
|---|---|---|---|---|---|---|
| python-snap7 | 3.9.1 | Gijs Molenaar / upstream contributors | MIT | https://github.com/gijzelaerr/python-snap7 | `compliance/licenses/python-snap7/LICENSE` | Exact artifact metadata and license reviewed; Python 3.11+ |
| s7commplus | 0.11.0 | Gijs Molenaar / upstream contributors | MIT; preserve HarpoS7 MIT and LGPL-3.0-or-later-derived zlib dictionary notices | https://github.com/gijzelaerr/s7commplus-python | `compliance/licenses/s7commplus/` | Exact artifact and bundled notices reviewed; Python 3.11+ |
| Alembic | 1.20.1 | Michael Bayer / SQLAlchemy contributors | MIT | https://github.com/sqlalchemy/alembic | https://github.com/sqlalchemy/alembic/blob/main/LICENSE | Exact PyPI metadata reviewed; artifact review pending |
| FastAPI | 0.170.5 | FastAPI contributors | MIT | https://github.com/fastapi/fastapi | https://github.com/fastapi/fastapi/blob/master/LICENSE | Exact PyPI metadata reviewed; transitive notices pending |
| pg8000 | 1.31.8 | pg8000 contributors | BSD-3-Clause | https://github.com/tlocke/pg8000 | https://github.com/tlocke/pg8000 | Exact PyPI metadata reviewed; artifact review pending |
| cryptography | 51.0.1 | The Python Cryptographic Authority / contributors | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography | `compliance/licenses/cryptography/` | Exact artifact metadata and license files reviewed |
| cffi | 2.1.1 | CFFI contributors | MIT-0 | https://github.com/python-cffi/cffi | `compliance/licenses/cffi/LICENSE` | Exact artifact metadata and license reviewed |
| pycparser | 3.12 | Eli Bendersky / contributors | BSD-3-Clause | https://github.com/eliben/pycparser | `compliance/licenses/pycparser/LICENSE` | Exact artifact metadata and license reviewed |
| SQLAlchemy | 2.1.10 | Michael Bayer / SQLAlchemy contributors | MIT | https://github.com/sqlalchemy/sqlalchemy | https://github.com/sqlalchemy/sqlalchemy/blob/main/LICENSE | Exact PyPI metadata reviewed; artifact review pending |
| Uvicorn | 0.58.0 | Encode contributors | BSD-3-Clause | https://github.com/Kludex/uvicorn | https://github.com/Kludex/uvicorn/blob/main/LICENSE.md | Exact PyPI metadata reviewed |
| PostgreSQL container | 17-trixie, digest `sha256:00bac32e99d4924150fa2a55aa5ae7ef0cea493b04f9484af55219ca20152a57` | PostgreSQL Global Development Group / official image maintainers | PostgreSQL License; image contents require artifact review | https://www.postgresql.org/ | https://www.postgresql.org/about/licence/ | Official image and exact digest selected; bundle review pending |
| Python container | 3.13-slim-trixie, digest `sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f` | Python Software Foundation / official image maintainers | PSF License; image contents require artifact review | https://github.com/docker-library/python | https://docs.python.org/3/license.html | Official image and exact digest selected; bundle review pending |
| Chart.js | 4.5.1 | Chart.js contributors | MIT | https://github.com/chartjs/Chart.js | `compliance/licenses/chart.js/LICENSE.md`; vendored browser asset at `src/s7_logger/api/vendor/chart.umd.min.js` | Exact npm artifact and SHA-1 package integrity reviewed; locally served UMD bundle |
| @kurkle/color (bundled with Chart.js) | 0.3.2 | Jukka Kurkela / contributors | MIT | https://github.com/kurkle/color | `compliance/licenses/kurkle-color/LICENSE.md` | Exact npm artifact and SHA-1 package integrity reviewed; bundled in the Chart.js UMD asset |

The following are development-only tools. They are locked for reproducible contributor workflows
but are not runtime or release dependencies:

| Component | Locked version | Author/maintainer | License | Source | License/notice location | Review status |
|---|---|---|---|---|---|---|
| uv | 0.14.0 | Astral and contributors | MIT OR Apache-2.0 | https://github.com/astral-sh/uv | https://github.com/astral-sh/uv | PyPI metadata reviewed |
| mypy | 1.20.2 | mypy contributors | MIT | https://github.com/python/mypy | https://github.com/python/mypy/blob/master/LICENSE | PyPI metadata reviewed |
| pytest | 8.4.2 | pytest contributors | MIT | https://github.com/pytest-dev/pytest | https://github.com/pytest-dev/pytest/blob/main/LICENSE | PyPI metadata reviewed |
| Ruff | 0.17.8 | Astral and contributors | MIT | https://github.com/astral-sh/ruff | https://github.com/astral-sh/ruff/blob/main/LICENSE | PyPI metadata reviewed |

The transitive dependencies and their exact locked versions are inventoried in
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
