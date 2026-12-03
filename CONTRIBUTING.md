# Contributing

Keep changes focused and retain failing/negative controls. Run
`python3 -m unittest discover -s tests -v` and `python3 -m compileall -q .`
in a source-only checkout. For cryptographic changes, also run the affected
live experiments from [docs/reproduce.md](docs/reproduce.md) and state exact
versions and limitations. Do not call a skipped or blocked test a pass.

Never include keys, credentials, private infrastructure identifiers or raw
machine-specific logs. Use example hostnames and configurable local paths.
Retain third-party licences. Original contributions are under MIT.

Use a ready pull request with a short summary, test results and remaining gaps.
This repository uses local code review and required GitHub CI on the current
head/base before merging, not Preloop or Sandchest. Briar self-review must be
labelled as self-review, not independent approval. Disclose assistance using
`Assisted-by: Briar` for Briar-assisted commits and PR descriptions.
