# personas-tools-impl (C4)

Plugin folder containing concrete tool implementations.
Includes an initial working `echo` tool example.

## GitHub PR Automation

The `github_pr` tool uses the GitHub REST API to create remote feature branches, commit proposed patch artifacts and open pull requests.

### Configuration

Set `GITHUB_TOKEN` in the server environment using a GitHub credential with the required contents and pull request permissions.

An empty configuration placeholder is provided in `infra/.env.example`. Real credentials must never be committed.

### Attribution

The originating surface and canonical user ID are obtained from the trusted request context and included in generated commit messages and pull request descriptions.

### Error Handling

Missing or invalid credentials and GitHub API failures produce unsuccessful tool results. The tool does not return simulated successful pull requests.

### Testing

Run the mocked credential and PR automation tests:

```bash
uv run pytest tests/test_github_pr_credentials.py -v
```

No real GitHub credentials or additional repositories are required for local unit testing.

### Limitations

The current implementation commits proposed patch artifacts rather than applying patches directly to source files. Live authenticated API testing requires a configured server credential.
