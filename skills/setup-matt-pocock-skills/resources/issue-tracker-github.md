# Issue Tracker: GitHub

Issues and specifications for this repository live as GitHub Issues. Use the `gh` CLI for all operations.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **Read an issue**: `gh issue view <number> --json number,title,body,labels,comments`.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Sub-issue linking**:
  - Preferred (`gh` 2.94+): `gh issue create --parent <parent-number> ...` or `gh issue edit <parent-number> --add-sub-issue <child-number>`.
  - Fallback: Put `Part of #<parent-number>` at the top of the child issue body.
- **Comment on an issue**: `gh issue comment <number> --body "..."`.
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`.
- **Close an issue**: `gh issue close <number> --comment "..."`.

The repository is inferred automatically from `git remote -v` when executing inside a clone.

## Pull Requests as a Triage Surface

**PRs as a request surface: no.** _(Flip to `yes` if external PRs should be triaged as feature requests; `/triage` reads this setting.)_

When set to `yes`, PRs follow the same lifecycle states using `gh pr` commands:
- **Read a PR**: `gh pr view <number> --comments` and `gh pr diff <number>`.
- **Comment / label / close**: `gh pr comment`, `gh pr edit --add-label`/`--remove-label`, `gh pr close`.

## Operational Workflows

- **Publish to the issue tracker**: Create a GitHub issue using `gh issue create`.
- **Fetch the relevant ticket**: Read the issue details as described in **Read an issue** above.

## Wayfinding Operations

Used by `/wayfinder` to manage deep exploratory efforts. The **map** is a parent issue, and **child tickets** represent individual tasks/questions.

- **Map**: A single issue labeled `wayfinder:map`, holding the *Notes*, *Decisions-so-far*, and *Fog* body.
- **Child ticket**: An issue linked to the map as a GitHub sub-issue (or linked via `Part of #<map>`). Labeled `wayfinder:<type>` (`research`, `prototype`, `grilling`, `task`).
- **Blocking Dependencies**: GitHub's native issue dependencies via `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`. Fallback: `Blocked by: #<number>` line at the top of the child body. A ticket is unblocked when all listed blockers are closed.
- **Frontier Query**: List open children of the map; select the first unblocked, unassigned ticket.
- **Claim**: `gh issue edit <number> --add-assignee @me` before starting work.
- **Resolve**: Append the finding to the child issue (`gh issue comment <number> --body "..."`), close it (`gh issue close <number>`), and record the decision in the map issue.
