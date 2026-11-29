# Frontend architecture

Next.js owns the support-agent interface. The App Router maps `src/app/page.tsx` to `/`. The root layout sets document metadata and imports the Tailwind stylesheet. TypeScript checks component props and module contracts before runtime.

| Path | Purpose |
| --- | --- |
| `src/app/` | Route entry points, layouts, and app-wide styles |
| `src/components/` | Shared UI once a second route or component needs it |
| `src/lib/auth-api.ts` | Browser client for session authentication and CSRF bootstrap |
| `src/test/` | Component tests and test setup |
| `public/` | Static assets when the UI needs them |

Use `@/` for imports across `src/`. Keep route-specific components near their route and promote reusable UI to `src/components/`. Use Server Components by default and introduce Client Components where interaction requires client-side state or browser APIs. The sign-in panel is a client component because it manages form state and calls the browser API.

## Session authentication

The root page checks `GET /api/auth/me/` on load. Django's HttpOnly session cookie is sent by the browser with `credentials: 'include'`. A sign-in first requests the CSRF bootstrap endpoint, then posts credentials with `X-CSRFToken`. After login, the page reads the user and role from `/api/auth/me/`. Logout obtains a fresh token and posts to the CSRF-protected logout endpoint. The CSRF value is kept in module memory only. Passwords are cleared from the form after successful login and are never stored in browser storage.

Set `NEXT_PUBLIC_API_BASE_URL` to the Django API base URL. Its local default is `http://localhost:8000/api`. This is a public URL setting and must not contain credentials. Django must allow the frontend origin in `DJANGO_FRONTEND_ORIGINS` and trust it for CSRF requests. See the [session and CSRF contract](authentication.md#csrf-cookies-and-origins) and [API routes](../api/endpoints.md#obtain-a-csrf-token).
