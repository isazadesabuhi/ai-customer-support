# Frontend

The Next.js App Router maps the support sign-in page to `/`. Page and layout files live in `src/app/`. The browser client in `src/lib/auth-api.ts` uses Django session cookies and the CSRF bootstrap endpoint. Tests use mocked `fetch` responses and do not require a backend account.

Use Node.js 24 LTS and npm 11. From this directory, run `npm ci` to install pinned dependencies and `npm run dev` to start the development server. See the [setup guide](../docs/development/setup.md) for Windows commands, validation, and environment configuration.
