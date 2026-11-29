# Frontend architecture

Next.js owns the support-agent interface. The App Router maps `src/app/page.tsx` to `/` and `src/app/conversations/[conversationId]/page.tsx` to a direct conversation-detail route. Both route entries remain Server Components. The shared client-side authentication panel owns session state and mounts the inbox or selected detail view after Django confirms the support user. The root layout sets document metadata and imports the Tailwind stylesheet. TypeScript checks component props and module contracts before runtime.

| Path | Purpose |
| --- | --- |
| `src/app/` | Route entry points, layouts, and app-wide styles |
| `src/components/` | Shared UI once a second route or component needs it |
| `src/lib/auth-api.ts` | Browser client for session authentication and CSRF bootstrap |
| `src/lib/conversations-api.ts` | Validated, read-only client for paginated conversation summaries |
| `src/components/conversations-inbox.tsx` | Status filter, paginated inbox, and recoverable request states |
| `src/components/conversation-detail.tsx` | Authenticated summary, chronological message history, and pagination |
| `src/test/` | Component tests and test setup |
| `public/` | Static assets when the UI needs them |

Use `@/` for imports across `src/`. Keep route-specific components near their route and promote reusable UI to `src/components/`. Use Server Components by default and introduce Client Components where interaction requires client-side state or browser APIs. The sign-in panel is a client component because it manages form state and calls the browser API.

## Session authentication

The root page checks `GET /api/auth/me/` on load. Django's HttpOnly session cookie is sent by the browser with `credentials: 'include'`. A sign-in first requests the CSRF bootstrap endpoint, then posts credentials with `X-CSRFToken`. After login, the page reads the user and role from `/api/auth/me/`. Logout obtains a fresh token and posts to the CSRF-protected logout endpoint. The CSRF value is kept in module memory only. Passwords are cleared from the form after successful login and are never stored in browser storage.

Set `NEXT_PUBLIC_API_BASE_URL` to the Django API base URL. Its local default is `http://localhost:8000/api`. This is a public URL setting and must not contain credentials. Django must allow the frontend origin in `DJANGO_FRONTEND_ORIGINS` and trust it for CSRF requests. See the [session and CSRF contract](authentication.md#csrf-cookies-and-origins) and [API routes](../api/endpoints.md#obtain-a-csrf-token).

## Conversations inbox

After authentication, `ConversationsInbox` requests the existing paginated conversation-list endpoint using session cookies and `cache: 'no-store'`. The status filter supports all conversations and the four backend status values. The UI uses API-provided `next` and `previous` only as availability indicators and creates its own page-number requests. Payloads are validated before rendering and stale requests are ignored after the user changes filters or pages.

A list `403` is followed by `/api/auth/me/`: an anonymous result returns the user to sign-in, while a still-authenticated result displays an access-denied state. Network, server, and invalid-response failures have a retry path. A successful empty result on a later page and the API's page-out-of-range response both offer recovery to page one.

## Conversation detail

The inbox links each subject to `/conversations/{conversationId}`. The direct detail route reuses `AuthPanel` as the session owner, then requests the summary before the nested paginated messages. A `403` is reconciled through `/api/auth/me/`; no conversation or message data is rendered when access is denied. API payloads are validated, message content is rendered as text, and stale requests are ignored. `next` and `previous` are availability indicators only; client requests use page numbers. The detail page adds no writes, analysis display, or draft controls.
