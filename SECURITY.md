# Security

The search database contains file paths, metadata, and extracted text. Store it on a trusted local drive with appropriate access controls. Compression does not encrypt its contents. Use a synthetic file or database when sharing a reproduction.

Please report vulnerabilities through the repository's private vulnerability reporting option when available. Keep real databases, logs, credentials, private paths, and crash dumps out of public issues. Provide the affected version, a short description, and steps using synthetic data.

Regular indexing and search leave original files unchanged. Complex parsers run in bounded child processes. File opening is delegated to the associated Windows application.
