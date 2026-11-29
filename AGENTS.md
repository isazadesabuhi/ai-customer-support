# Repository engineering instructions

- Read the selected specification, inspect `git status`, and review related implementations, dependencies, and tests before editing. Preserve unrelated changes. Follow the [task workflow](docs/tasks/README.md).
- Follow the project's Python, Django, TypeScript, and Next.js [development conventions](docs/development/conventions.md). Keep changes small and testable. Add dependencies only when they solve a concrete requirement that existing tools cannot meet.
- Preserve public APIs and existing compatibility unless a requirement justifies a change. Document justified contract changes and cover them with tests.
- Preserve authentication, authorization, CSRF, and data access boundaries. Keep secrets out of Git, logs, and browser-visible configuration.
- Use fake LLM clients in automated tests and mock provider transports when testing adapters. Make paid provider requests only with explicit authorization.
- Run the applicable [tests and quality checks](docs/development/testing.md). Record actual results, limitations, and unverified conditions. Mark work Completed only after its acceptance criteria and required checks pass.
- Implement the selected task and stop after reporting it. Start follow-up work, commit, or push only when explicitly requested.
