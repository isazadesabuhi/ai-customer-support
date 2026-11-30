# Repository engineering instructions

- Follow the repository's three-stage [task workflow](docs/tasks/README.md): specify, implement, then independently review. Do not implement during specification or begin another task after reporting the selected one.
- Before editing, read the selected specification, inspect `git status`, and review related implementations, dependencies, tests, architecture, and project conventions. Preserve unrelated changes.
- Follow the project's Python, Django, TypeScript, and Next.js [development conventions](docs/development/conventions.md). Keep changes small and testable. Add dependencies only when they solve a concrete requirement that existing tools cannot meet.
- Preserve public APIs and existing compatibility unless a requirement justifies a change. Document justified contract changes and cover them with tests.
- Preserve authentication, authorization, CSRF, and data access boundaries. Keep secrets out of Git, logs, and browser-visible configuration.
- Use fake LLM clients in automated tests and mock provider transports when testing adapters. Make paid provider requests only with explicit authorization.
- Run applicable [tests and quality checks](docs/development/testing.md). Record actual evidence, limitations, and unverified conditions. Mark work Completed only after required acceptance criteria and verification gates pass. Tests alone do not establish production readiness.
- Prefer a fresh, independent review context. Review the specification, actual diff, implementation, and tests directly; reproduce suspected defects where practical. Fix confirmed in-scope issues and record unresolved findings. Optional production hardening does not block a correctly scoped task.
- Implement the selected task and stop after reporting it. Start follow-up work, commit, or push only when explicitly requested.

## Selecting the next task

- Follow roadmap order among tasks marked Not Started and work on one eligible task at a time.
- Before starting, check the selected task's actual dependencies. A partially completed task may remain open if its outstanding work does not block implementation or verification of the selected task.
- Never mark a partially completed task Completed until its remaining acceptance criteria are satisfied. Preserve outstanding work and blockers in the progress tracker.
- Before deployment or production-readiness work, review all partially completed tasks and identify which unresolved criteria must be completed first.
- Do not silently skip required verification or claim production readiness while mandatory acceptance criteria remain unresolved.
