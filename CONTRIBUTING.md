# Contributing to Meteor GRAVES

Issues, reproducible test results, observations and code contributions are
welcome. This is an experimental scientific instrument rather than a
validated automatic meteor classifier.

## Reporting an issue

Include the exact version or Git commit, operating system/architecture,
Python and SDR driver versions, receiver, antenna, locator, UTC interval,
effective configuration and relevant health log excerpts. Describe expected
and observed behavior and whether an RF device is needed to reproduce it.
Redact sensitive information and do not attach large observation archives
to ordinary issues.

## Proposing a change

1. Open an issue describing the problem, evidence and intended outcome.
2. Use a separate branch and keep changes focused.
3. Add deterministic tests for behavior, error handling and affected schemas.
4. Explain scientific effects, backward compatibility, and data migration
   requirements (if any).
5. Update README.md, CHANGELOG.md and affected documents.
6. Open a pull request with test commands, actual results and remaining risks.

Use Python 3.11 and the pinned dependencies in requirements-dev.txt:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m unittest discover -v
```

The test modules live in `tests/`. Run full discovery from the repository root
(as shown above), or select a module with, for example,
`python -m unittest tests.test_detector -v`. Keep the regression fixtures in
`tests/fixtures/` unchanged unless a separately justified validation change
requires it.

On Windows use PowerShell activation via `.venv\Scripts\Activate.ps1`.
Desktop test results do not replace Raspberry Pi and receiver validation.

## Data submissions

Provide the session identifier, acquisition version, observing conditions,
effective configuration, original candidate ID, and review rationale.
Separate real and synthetic observations. Do not relabel an ambiguous event
as a confirmed meteor. Do not edit original live archives or candidate CSVs.

Only submit datasets you have the right to redistribute. Agree on a
persistent external data location for large datasets and include checksums.

## License and citation

See [LICENSE](LICENSE) and [CITATION.cff](CITATION.cff). Cite the exact
software version or commit used in any research output.
