# Versions and licenses in the observed installed environment

On 2026-12-04, importlib.metadata and **license files in the installed dist-info directories** were inspected, not upstream master. The interpreter was Python 3.11.9. The review covered the code's direct dependencies and their active base transitive closure for that Python version; runtime import tracing was not performed. License-file hashes, exact metadata requirements, and versions are recorded in [dependency-evidence.json](dependency-evidence.json). This does not establish wheel provenance or the absence of local modifications.

| Package | Version | License evidence for the installed version |
| --- | --- | --- |
| python-telegram-bot | 22.8 | Metadata: LGPL-3.0-only; LICENSE.lesser: LGPL v3; LICENSE: GPL v3, incorporated by the LGPL; LICENSE.dual explicitly permits choosing GPLv3/LGPLv3. The presence of GPL text does not override the LGPL metadata |
| pyzipper | 0.4.0 | MIT, plus LICENSE.python for code borrowed from Python zipfile (includes historical Python notices) |
| pycryptodomex | 3.24.1 | LICENSE.rst: public-domain PyCrypto code and BSD-2-Clause contributions |
| httpx | 0.28.1 | BSD-3-Clause |
| httpcore | 1.0.9 | BSD-3-Clause |
| anyio | 4.13.0 | MIT |
| certifi | 2026.4.22 | MPL-2.0, notice for the modified Mozilla CA bundle |
| idna | 3.13 | BSD-3-Clause |
| typing_extensions | 4.15.0 | PSF-2.0, bundled Python notices |
| h11 | 0.16.0 | MIT |

`pyminizip` is **not installed** in the inspected environment: there is no exact installed version to report. Its import inside the ZIP function is guarded by try/except with a fallback to pyzipper. It is therefore excluded from observed requirements; a PyPI classifier is not used as license evidence for an invented installed version.

## Components not supplied

- VanitySearch.exe: the exact release, build, modifications, and provenance have not been established. A possible upstream, JeanLucPons/VanitySearch, uses GPL v3; this is **not an attestation of the existing EXE**.
- oclvanitygen++.exe: the same limitations apply; a possible upstream, 10gic/vanitygen-plusplus, uses AGPL v3.
- The cloud binary, media, credentials, data, and binary packages were not copied.
- This directory does not distribute the Python runtime; the observed version does not establish a reproducible environment.

No license has been assigned to the project's three modules: confirm authorship, third-party fragments, and publication rights with the owner. A release requires verified wheel/sdist hashes and provenance, a clean installation, assessment of GPL/AGPL/LGPL obligations, and corresponding source and notices where required for distribution. Separate processes do not constitute a legal opinion on license compatibility.

## Publication boundary

Third-party libraries, their sources, and their binaries are not vendored here; the table and manifest preserve existing license evidence and notice hashes, but do not replace the licenses of packages supplied separately. No existing license file in staging was removed. The owner's publication authorization has been obtained; separate verification of fragment authorship remains incomplete. The original wrapper also references venomous0x/vanitygen-plusplus; the discrepancy with the possible upstream above underscores that the EXE's exact provenance is unverified.
