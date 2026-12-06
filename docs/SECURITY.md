# Security policy (pre-release)

FileSearch Explorer is currently an unpublished release candidate; no public support or security reporting channel has been established. Before publication the maintainer must configure private vulnerability reporting and a supported-version policy. Do not post real databases, logs, file paths, document samples, credentials, or crash dumps in a public issue. Reproduce using synthetic files only.

The search database includes extracted text, metadata, and paths. Compression is NOT encryption. Store it on a trusted, access-controlled local volume. Do not open databases supplied by unknown parties. Running without administrator privileges is recommended. Opening a document delegates to an external application and does not guarantee that the document is safe. See SECURITY_REVIEW.md and RELEASE_CHECKLIST.md for limitations and outstanding release blockers.
