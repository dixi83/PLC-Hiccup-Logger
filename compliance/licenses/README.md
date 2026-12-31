# License Texts and Additional Notices

This directory preserves exact license texts and bundled notices for the reviewed runtime
dependencies. `packages/` is generated from the exact installed artifacts in `uv.lock`.

The separately curated directories preserve reviewed PLC and frontend assets:

- `python-snap7/`: MIT.
- `s7commplus/`: MIT, HarpoS7 MIT attribution, and the S7CommPlusDriver-derived zlib notice.
  The directory also retains the complete LGPL-3.0 and GPL-3.0 texts referenced by that notice.
- `cryptography/`: Apache-2.0 and BSD-3-Clause terms.
- `cffi/`: MIT-0.
- `pycparser/`: BSD-3-Clause.

The copied files and their hashes in the dependency inventory are the artifact evidence for the
completed runtime dependency review. Refresh them whenever a dependency changes.
