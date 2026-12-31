# Licensing and Attribution Policy

**Status:** Confirmed project licensing decision

## 1. Application license

PLC-Hiccup-Logger is **Source Available – Apache 2.0 with Commons Clause 1.0**.
The definitive terms are in `LICENSE`; attribution is in `NOTICE`.

Under Apache 2.0 and the Commons Clause:

- free use and commercial internal use are allowed;
- the source may be viewed, modified, forked, and redistributed under the applicable terms;
- the Software itself may not be sold as defined by the Commons Clause;
- nearly unchanged resale or sale under another name is not allowed;
- a larger product or service with independent, substantial added value is not automatically
  prohibited;
- commercial hosting or consulting is prohibited only where the official Commons Clause
  definition of "Sell" is met.

This is not OSI Open Source. Do not describe the application as unrestricted or unqualified
Open Source. All further distributions and modified versions must preserve the license and the
original-source attribution.

## 2. Third-party components

Each third-party dependency is governed by its own license. The Commons Clause applies only to
project-owned code and documentation and does not change or replace any dependency license.

Before adding or upgrading a dependency:

1. Verify the exact package and version.
2. Verify its declared license and obtain the license text from the canonical source repository or distribution.
3. Review relevant transitive dependencies.
4. Check whether source notices, attribution, or additional notices are required.
5. Record the dependency, version, authors/maintainers, license, source URL, and license-file URL in `THIRD_PARTY_NOTICES.md`.
6. Re-run the review when the dependency is upgraded.

Do not rely only on a package registry's short license label where the upstream project includes additional notices or bundled third-party material.

## 3. Dependency scope

The implemented release uses the exact versions in `uv.lock`, the dependency inventory, and the
CycloneDX SBOM. The complete license/notice files from the installed runtime artifacts are copied
to `compliance/licenses/packages/`.

| Component | Purpose | Initial source | License notes |
|---|---|---|---|
| `python-snap7` | Classic S7 communication for S7-300/400 | https://github.com/gijzelaerr/python-snap7 | Current project/package metadata indicates MIT; verify the exact pinned release. |
| `s7commplus` | S7CommPlus symbolic access for S7-1200/1500 | https://github.com/gijzelaerr/s7commplus-python | PyPI metadata indicates MIT, while upstream documentation also identifies bundled zlib dictionaries derived from an LGPL-3.0 project and supplies an additional notice. Preserve all bundled notices. |
| FastAPI | Python web/API framework | https://github.com/fastapi/fastapi | Verify license for pinned release. |
| PostgreSQL | Database | https://www.postgresql.org/about/licence/ | PostgreSQL License; verify server image and packaged components. |
| Chart.js | Browser charting | https://github.com/chartjs/Chart.js | Verify license for pinned release. |
| Docker Compose | Local container orchestration | https://docs.docker.com/compose/ | Review applicable Docker distribution terms for the deployment environment. |

## 4. Attribution in the application

Provide an **About / Licenses** page containing:

- application name and version;
- application copyright/rights-holder statement;
- list of third-party components;
- authors/maintainers where identified by upstream;
- component version;
- license name;
- source/repository link;
- license text or link to the license text, as required.

Ship the same information in `THIRD_PARTY_NOTICES.md` and preserve full license texts in a suitable `licenses/` directory when required.

## 5. Source attribution

Every further distribution must preserve:

- Project: PLC-Hiccup-Logger
- Original source: https://github.com/dixi83/PLC-Hiccup-Logger
- Copyright and attribution in `NOTICE`
- the complete project `LICENSE`
- third-party notices and license texts

The in-application About / Licenses panel exposes the same project attribution and downloadable
text.

## 6. Release checklist

Before every release:

- [x] Generate or update a dependency inventory/SBOM.
- [x] Verify all direct and transitive runtime dependency licenses.
- [x] Update `THIRD_PARTY_NOTICES.md`.
- [x] Include required license texts and notices in the release artifact.
- [x] Include the definitive project license.
- [x] Check vendored assets for required notices.
