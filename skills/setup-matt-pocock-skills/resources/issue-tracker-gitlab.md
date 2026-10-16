# Issue Tracker: GitLab

Issues and specifications for this repository live as GitLab Issues. Use the `glab` CLI for all operations.

## Conventions

- **Create an issue**: `glab issue create --title "..." --description "..."`.
- **Read an issue**: `glab issue view <id>`.
- **List issues**: `glab issue list --all` with appropriate `--label` and status flags.
- **Comment on an issue**: `glab issue note <id> --message "..."`.
- **Apply / remove labels**: `glab issue update <id> --label "..."` / `--unlabel "..."`.
- **Close an issue**: `glab issue close <id>`.

## Pull Requests (Merge Requests) as a Triage Surface

**PRs/MRs as a request surface: no.** _(Flip to `yes` if external merge requests should be triaged as feature requests; `/triage` reads this setting.)_

When set to `yes`, merge requests follow equivalent `glab mr` commands:
- **Read an MR**: `glab mr view <id>` and `glab mr diff <id>`.
- **Comment / label / close**: `glab mr note`, `glab mr update --label`, `glab mr close`.

## Operational Workflows

- **Publish to the issue tracker**: Create a GitLab issue using `glab issue create`.
- **Fetch the relevant ticket**: Read the issue details as described in **Read an issue** above.
