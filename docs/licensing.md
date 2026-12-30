# Licensing and Attribution Policy

**Status:** Requirements agreed; final legal text requires review

## 1. Application license intent

The application is intended to be distributed under a proprietary/restricted-use license that:

- permits internal use in commercial operations;
- permits installation and operation by the licensed organization for its own internal monitoring purposes;
- prohibits selling or reselling the application;
- prohibits redistribution, sublicensing, or making the application available as a third-party service unless separately authorized in writing;
- requires preservation of the application's own attribution and all third-party attribution notices.

This is not an OSI-approved open-source license. Access to source code, if provided, does not by itself grant rights to redistribute or resell it.

A draft outline is provided in `LICENSE-DRAFT.md`. Replace the rights-holder placeholder and obtain legal review before using it as an enforceable license.

## 2. Third-party components

Each third-party dependency is governed by its own license. The application's restricted-use terms do not override those licenses.

Before adding or upgrading a dependency:

1. Verify the exact package and version.
2. Verify its declared license and obtain the license text from the canonical source repository or distribution.
3. Review relevant transitive dependencies.
4. Check whether source notices, attribution, or additional notices are required.
5. Record the dependency, version, authors/maintainers, license, source URL, and license-file URL in `THIRD_PARTY_NOTICES.md`.
6. Re-run the review when the dependency is upgraded.

Do not rely only on a package registry's short license label where the upstream project includes additional notices or bundled third-party material.

## 3. Initial candidate dependencies

These are candidates, not a frozen dependency lock. Verify the exact version and complete license bundle when they are selected for implementation.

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

## 5. Source attribution versus source-code disclosure

For this project, the confirmed requirement is attribution of authors, libraries, licenses, and source links. It does not mean that the application's own source code must be published. If source-code publication is later desired, treat it as a separate licensing decision.

## 6. Release checklist

Before every release:

- [ ] Generate or update a dependency inventory/SBOM.
- [ ] Verify all direct and transitive dependency licenses.
- [ ] Update `THIRD_PARTY_NOTICES.md`.
- [ ] Include required license texts and notices in the release artifact.
- [ ] Confirm the application's own restricted-use license is included.
- [ ] Check that no dependency has been vendored or modified without preserving its required notices.
