# Frontend architecture

Next.js owns the support-agent interface. The App Router maps `src/app/page.tsx` to `/`, `src/app/demo/page.tsx` to an unauthenticated deterministic demonstration, and `src/app/conversations/[conversationId]/page.tsx` to a direct conversation-detail route. Route entries remain Server Components; focused client components own interactive state. The shared client-side authentication panel owns session state and mounts the inbox or selected detail view after Django confirms the support user. The root layout sets document metadata and imports the Tailwind stylesheet. TypeScript checks component props and module contracts before runtime.

| Path | Purpose |
| --- | --- |
| `src/app/` | Route entry points, layouts, and app-wide styles |
| `src/components/` | Shared UI once a second route or component needs it |
| `src/lib/auth-api.ts` | Browser client for session authentication and CSRF bootstrap |
| `src/lib/conversations-api.ts` | Validated, read-only client for paginated conversation summaries |
| `src/lib/analysis-api.ts` | Validated session/CSRF client for message analysis and persisted job polling |
| `src/components/conversations-inbox.tsx` | Status filter, paginated inbox, and recoverable request states |
| `src/components/conversation-detail.tsx` | Authenticated summary, chronological message history, and pagination |
| `src/components/ai-analysis-panel.tsx` | Customer-message analysis submission, bounded job polling, and label display |
| `src/lib/drafts-api.ts` | Validated, scoped draft reads and CSRF-protected optimistic-concurrency writes |
| `src/components/draft-review-panel.tsx` | Permission-gated draft editing and human review controls |
| `src/app/demo/page.tsx` | Server Component entry point for the public-safe simulated demo |
| `src/components/public-demo.tsx` | Client-local synthetic conversations and non-persistent demo review interactions |
| `src/test/` | Component tests and test setup |
| `public/` | Static assets when the UI needs them |

Use `@/` for imports across `src/`. Keep route-specific components near their route and promote reusable UI to `src/components/`. Use Server Components by default and introduce Client Components where interaction requires client-side state or browser APIs. The sign-in panel is a client component because it manages form state and calls the browser API.

## Accessibility patterns

Use native links, buttons, inputs, and selects with visible labels. Repeated analysis actions keep the visible button text at the beginning of their message-specific accessible names. Keep status regions mounted so their text can update during analysis and draft review. Move focus to a nearby heading before a user action removes or disables its control. Discarding an edit returns focus to the draft field. Routine polling leaves focus in place. Render customer messages and drafts as text. The [TASK-024 verification tracker](../tasks/progress.md#task-024-follow-up-browser-verification) records the browser evidence and outstanding interactive and screen-reader checks.

The production-build Playwright suite (`npm run test:browser` in `frontend/` after `npm run build` and `npx playwright install chromium`) covers keyboard navigation, axe, contrast and reflow with synthetic API responses. See the [earlier browser verification](../tasks/progress.md#task-024-follow-up-accessibility-verification-2026-12-01).

## Session authentication

The root page checks `GET /api/auth/me/` on load. Django's HttpOnly session cookie is sent by the browser with `credentials: 'include'`. A sign-in first requests the CSRF bootstrap endpoint, then posts credentials with `X-CSRFToken`. After login, the page reads the user and role from `/api/auth/me/`. Logout obtains a fresh token and posts to the CSRF-protected logout endpoint. The CSRF value is kept in module memory only. Passwords are cleared from the form after successful login and are never stored in browser storage.

Set `NEXT_PUBLIC_API_BASE_URL` to the Django API base URL. Its local default is `http://localhost:8000/api`. This is a public URL setting and must not contain credentials. Django must allow the frontend origin in `DJANGO_FRONTEND_ORIGINS` and trust it for CSRF requests. See the [session and CSRF contract](authentication.md#csrf-cookies-and-origins) and [API routes](../api/endpoints.md#obtain-a-csrf-token).

## Conversations inbox

After authentication, `ConversationsInbox` requests the existing paginated conversation-list endpoint using session cookies and `cache: 'no-store'`. The status filter supports all conversations and the four backend status values. The UI uses API-provided `next` and `previous` only as availability indicators and creates its own page-number requests. Payloads are validated before rendering and stale requests are ignored after the user changes filters or pages.

A list `403` is followed by `/api/auth/me/`: an anonymous result returns the user to sign-in, while a still-authenticated result displays an access-denied state. Network, server, and invalid-response failures have a retry path. A successful empty result on a later page and the API's page-out-of-range response both offer recovery to page one.

## Conversation detail

The inbox links each subject to `/conversations/{conversationId}`. The direct detail route reuses `AuthPanel` as the session owner, then requests the summary before the nested paginated messages. A `403` is reconciled through `/api/auth/me/`; no conversation or message data is rendered when access is denied. API payloads are validated, message content is rendered as text, and stale requests are ignored. `next` and `previous` are availability indicators only; client requests use page numbers. Customer messages expose a read-only AI analysis action using the existing CSRF-protected submission and scoped asynchronous job endpoints. Polling is bounded and abortable; persisted labels and draft availability are displayed without rendering draft content, which remains in TASK-023.

For users with `support.view_draftresponse`, the page loads each visible customer message's nested draft collection with a read-only GET. This makes previously persisted drafts available after refresh without an analysis POST; messages without drafts render no draft panel. When an analysis job succeeds, its existing `onAnalysisReady` notification increments that message's draft refresh token and triggers another scoped GET, so a newly persisted draft appears without a page reload or second analysis submission. Older overlapping draft reads are ignored. This currently means one scoped draft-list request per customer message on the visible page, plus a refresh after analysis success, because the API has no conversation-wide draft list. Draft edits and decisions use explicit permissions from the current session profile and the exact server `updated_at` value as the revision. Unsaved edits block review until explicitly saved or discarded. Conflicts and uncertain writes reload authoritative server state. Review changes only the draft state; it never sends a customer message.

## Support performance dashboard

The authenticated workspace links eligible managers and superusers to `/dashboard`. Direct navigation uses the same session gate as conversations. The page reads the [dashboard API](../api/endpoints.md#read-the-support-dashboard) with credentials and displays the UTC reporting period, current ticket statuses, recorded analysis outcomes, and human review decisions. The client distinguishes missing duration samples from a measured zero, offers retry for unavailable data, and clears the dashboard when the session expires.

## Simulated public demo

`/demo` is a separate, unauthenticated route for portfolio visitors. It uses three fixed fictional scenarios and code-authored illustrative labels and drafts. It does not import the API clients, authenticate, contact Django or an LLM, read database seed data, or persist visitor input. Scenario selection, editing, saving, discarding, and simulated review status are held in React memory and reset on reload. The UI prominently states that the AI-like labels are simulated and no message is sent. This local route is not evidence of a hosted public deployment; hosting remains part of TASK-032.
