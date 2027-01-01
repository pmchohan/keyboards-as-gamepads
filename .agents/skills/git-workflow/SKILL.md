---
name: git-workflow
description: Make focused local Git commits at verified milestones during repository implementation work.
---

# Git workflow

- Inspect `git status --short` and the diffs at the start. Keep track of changes that were already present so they can be preserved.
- Commit each independently useful change after its relevant checks pass. During a longer task, commit at verified milestones. Use a single commit for a small task that delivers one change.
- Stage only the files or hunks for the current milestone. Review `git diff --cached --check` and `git diff --cached` before committing. Preserve unrelated staged work. If the changes cannot be isolated safely, leave the commit pending and explain why.
- Use a short, specific commit subject in the imperative mood. Check `git status --short` afterward and include the commit hashes in the completion report.
- Keep commits local unless the user asks to push. Honor requests to leave changes uncommitted.
