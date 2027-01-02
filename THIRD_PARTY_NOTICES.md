# Third-Party Notices

PLC-Hiccup-Logger's **Source Available – Apache 2.0 with Commons Clause 1.0** project license
applies only to project-owned code and documentation. The Commons Clause does not apply to any
third-party component below. Each component retains its own license and source attribution.

Project: PLC-Hiccup-Logger

Original source: https://github.com/dixi83/PLC-Hiccup-Logger

The exact runtime dependency artifacts were reviewed and their installed license/notice files
were copied to `compliance/licenses/packages/`. The complete dependency graph and exact versions
are recorded in `compliance/dependency-inventory.json` and the generated CycloneDX SBOM.

| Component | Version shipped | Author/maintainer | License | Source | License/notice location | Review status |
|---|---|---|---|---|---|---|
| python-snap7 | 3.9.1 | Gijs Molenaar / upstream contributors | MIT | https://github.com/gijzelaerr/python-snap7 | `compliance/licenses/python-snap7/LICENSE` | Exact artifact metadata and license reviewed; Python 3.11+ |
| s7commplus | 0.11.0 | Gijs Molenaar / upstream contributors | MIT; preserve HarpoS7 MIT and LGPL-3.0-or-later-derived zlib dictionary notices | https://github.com/gijzelaerr/s7commplus-python | `compliance/licenses/s7commplus/` and `compliance/licenses/packages/s7commplus-0.11.0/` | Exact artifact, additional notice, and complete LGPL/GPL texts reviewed; Python 3.11+ |
| Alembic | 1.20.1 | Michael Bayer / SQLAlchemy contributors | MIT | https://github.com/sqlalchemy/alembic | `compliance/licenses/packages/alembic-1.20.1/` | Exact artifact reviewed |
| FastAPI | 0.170.5 | FastAPI contributors | MIT | https://github.com/fastapi/fastapi | `compliance/licenses/packages/fastapi-0.170.5/` | Exact artifact reviewed |
| pg8000 | 1.31.8 | pg8000 contributors | BSD-3-Clause | https://github.com/tlocke/pg8000 | `compliance/licenses/packages/pg8000-1.31.8/` | Exact artifact reviewed |
| cryptography | 51.0.1 | The Python Cryptographic Authority / contributors | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography | `compliance/licenses/cryptography/` | Exact artifact metadata and license files reviewed |
| cffi | 2.1.1 | CFFI contributors | MIT-0 | https://github.com/python-cffi/cffi | `compliance/licenses/cffi/LICENSE` | Exact artifact metadata and license reviewed |
| pycparser | 3.12 | Eli Bendersky / contributors | BSD-3-Clause | https://github.com/eliben/pycparser | `compliance/licenses/pycparser/LICENSE` | Exact artifact metadata and license reviewed |
| SQLAlchemy | 2.1.10 | Michael Bayer / SQLAlchemy contributors | MIT | https://github.com/sqlalchemy/sqlalchemy | `compliance/licenses/packages/sqlalchemy-2.1.10/` | Exact artifact reviewed |
| Uvicorn | 0.58.0 | Encode contributors | BSD-3-Clause | https://github.com/Kludex/uvicorn | https://github.com/Kludex/uvicorn/blob/main/LICENSE.md | Exact PyPI metadata reviewed |
| wsproto | 1.3.2 | python-hyper contributors | MIT | https://github.com/python-hyper/wsproto | `compliance/licenses/packages/wsproto-1.3.2/` | Exact PyPI metadata and installed license reviewed; required for Uvicorn WebSocket transport |
| PostgreSQL container | 17-trixie, digest `sha256:00bac32e99d4924150fa2a55aa5ae7ef0cea493b04f9484af55219ca20152a57` | PostgreSQL Global Development Group / official image maintainers | PostgreSQL License; third-party image contents retain upstream terms | https://www.postgresql.org/ | https://www.postgresql.org/about/licence/ | Official image and exact digest selected |
| Python container | 3.13-slim-trixie, digest `sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f` | Python Software Foundation / official image maintainers | PSF License; third-party image contents retain upstream terms | https://github.com/docker-library/python | https://docs.python.org/3/license.html | Official image and exact digest selected |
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

## Reviewed runtime dependency inventory

All direct and transitive runtime dependencies below are locked in `uv.lock`. Exact installed
license and notice artifacts are retained under `compliance/licenses/packages/`.

| Component | Version | License | Source | Copied artifact notices |
|---|---:|---|---|---|
| alembic | 1.20.1 | MIT | https://github.com/sqlalchemy/alembic | 1 |
| annotated-doc | 0.0.7 | MIT | https://github.com/fastapi/annotated-doc | 1 |
| asn1crypto | 1.5.1 | MIT | https://github.com/wbond/asn1crypto | 1 |
| annotated-types | 0.9.0 | MIT | https://github.com/annotated-types/annotated-types | 1 |
| anyio | 4.17.0 | MIT | https://github.com/agronholm/anyio | 1 |
| click | 8.5.1 | BSD-3-Clause | https://github.com/pallets/click/ | 1 |
| cffi | 2.1.1 | MIT-0 | https://github.com/python-cffi/cffi | 1 |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography | 3 |
| mako | 1.4.3 | MIT | https://github.com/sqlalchemy/mako | 1 |
| markupsafe | 3.0.4 | BSD-3-Clause | https://github.com/pallets/markupsafe | 1 |
| fastapi | 0.170.5 | MIT | https://github.com/fastapi/fastapi | 1 |
| h11 | 0.16.0 | MIT | https://github.com/python-hyper/h11 | 1 |
| idna | 3.22 | BSD-3-Clause | https://github.com/kjd/idna | 1 |
| opentelemetry-api | 1.46.2 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python | 1 |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic | 1 |
| pydantic-core | 2.50.5 | MIT | https://github.com/pydantic/pydantic/tree/main/pydantic-core | 1 |
| pg8000 | 1.31.8 | BSD-3-Clause | https://github.com/tlocke/pg8000 | 1 |
| pycparser | 3.12 | BSD-3-Clause | https://github.com/eliben/pycparser | 1 |
| python-dateutil | 4.0.0 | BSD-3-Clause | https://github.com/dateutil/dateutil | 2 |
| python-snap7 | 3.9.1 | MIT | https://github.com/gijzelaerr/python-snap7 | 1 |
| scramp | 1.5.0 | MIT-0 | https://github.com/tlocke/scramp | 1 |
| s7commplus | 0.11.0 | MIT plus bundled additional notices | https://github.com/gijzelaerr/s7commplus-python | 4 |
| sqlalchemy | 2.1.10 | MIT | https://github.com/sqlalchemy/sqlalchemy | 2 |
| starlette | 1.11.2 | BSD-3-Clause | https://github.com/Kludex/starlette | 1 |
| typing-inspection | 0.4.5 | MIT | https://github.com/pydantic/typing-inspection | 1 |
| tzdata | 2026.6 | Apache-2.0 | https://github.com/python/tzdata | 2 |
| typing-extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions | 1 |
| uvicorn | 0.58.0 | BSD-3-Clause | https://github.com/Kludex/uvicorn | 1 |
| wsproto | 1.3.2 | MIT | https://github.com/python-hyper/wsproto | 1 |

## Release maintenance checklist

- [x] List every direct runtime dependency.
- [x] Include transitive dependencies in the SBOM and dependency inventory.
- [x] Record the exact shipped version of each component.
- [x] Verify the actual license file for each pinned runtime version.
- [x] Copy required runtime license texts/notices into the release bundle.
- [x] Preserve author/copyright statements and source links.
- [x] Review bundled third-party assets separately.
- [x] Update this file after every dependency change.
