# ly-to-musicxml docs

This directory holds project-specific documentation beyond the top-level README.

Current status: version 0.2.0 of the sesh-ai-app fork. The tests run against LilyPond 2.27.6, convert hand-written snippets for every supported feature, and check every output against the MusicXML schema. The TestPyPI and PyPI notes in `docs/getting-started.md` and `docs/publishing.md` describe upstream's 0.1.1.

## Contents

- [Getting started](getting-started.md)
- [CLI reference](cli.md)
- [Architecture](architecture.md)
- [Troubleshooting](troubleshooting.md)
- [Publishing](publishing.md)
- [Known limitations](ly-to-musicxml-limitations.md)

## Scope

Use the top-level `README.md` for the quick project overview.
Use the pages in `docs/` for more task-oriented reference and maintenance notes.

Documentation map:

- `README.md`: quick start, installation, and validation commands
- `docs/getting-started.md`: source and package install flows
- `docs/cli.md`: CLI arguments and output layout
- `docs/architecture.md`: compiler-assisted pipeline and module layout
- `docs/troubleshooting.md`: interpreter, LilyPond, and output issues
- `docs/publishing.md`: build, trusted publishing, and TestPyPI verification
- `docs/ly-to-musicxml-limitations.md`: current limits and audit notes