# Source (not sent to the model)

- Report: CVE-2017-16876 / PYSEC-2017-18, mistune versions before 0.8.1. `report.md` summarizes that record in our own words; it contains no example attack.
- `vulnerable/`: mistune 0.8. `fixed/`: mistune 0.8.1. Written by Hsiaoming Yang, BSD license.
- The library's code is not in this repository. `python example_report/download.py` downloads it from PyPI, verifies the SHA-256 hash and changes the two lines below.
- Only two lines were changed: `__version__` was set to `0.8.x` in both, so that the model cannot tell from it which variant is fixed, and the e-mail address was removed from the `__author__` line.
- `context.md` is a scenario written by Claude; it is not part of the CVE record.

## Result (30 December 2026)

- mistune 0.8: proven. 0.8.1: refuted. Both with the first recipe; $0.18 in total (list price).
- The recipe written for 0.8.1 was also tried on 0.8 and saw the flaw, so the refutation is not hollow.
- One CVE, two trials: this does not give a success rate. The vulnerability is old and public, so the model may know it from its training.
