# Frontend

The Next.js App Router maps the support workspace to `/`. The root page is a Server Component; client components own Django session authentication and the conversations inbox. `src/lib/auth-api.ts` handles session cookies and CSRF bootstrap. `src/lib/conversations-api.ts` validates paginated conversation summaries from Django. Tests use mocked `fetch` responses and do not require a backend account.

Use Node.js 24 LTS and npm 11. From this directory, run `npm ci` to install pinned dependencies and `npm run dev` to start the development server. See the [setup guide](../docs/development/setup.md) for Windows commands, validation, and environment configuration.
