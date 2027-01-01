# Contributing to Callweft

Share a minimal synthetic folder, the query, the expected first match and the
actual result. Replace real paths, filenames and identifiers. Do not include
private code, logs, customer data, credentials or files from an actual project.

For a new language rule, add a positive example and an unrelated same-name case.
For a ranking change, verify tie order and the result limit. Keep analysis local,
read-only and free of third-party runtime dependencies.

Run `python -I -B -S test_callweft.py` and both quick-start searches in [README](README.md).
The ignore file is an allowlist. Review every new file and add only intended source
paths to that list before staging. Check the staged file list. Never force-add a
working directory. Contributions must be yours to share under the [MIT license](LICENSE).
