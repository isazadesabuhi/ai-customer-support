# TASK-024 — Accessibility and Usability Improvements

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 4 — Frontend |
| Priority | High |
| Status | Partially Completed |
| Dependencies | TASK-019, TASK-020, TASK-021, TASK-022, TASK-023 |
| Related documents | [Frontend architecture](../architecture/frontend.md), [development conventions](../development/conventions.md), [testing guide](../development/testing.md) |

## Context

The authenticated frontend includes sign-in, a filtered inbox, conversation detail, analysis status, and draft review interactions. Individual features provide labels and responsive layouts, but the completed workflow needs a focused accessibility and usability audit across pages and states. This task improves the implemented support-agent experience without changing backend behavior or adding product workflows.

## Objective

Make the authenticated support workflow perceivable, keyboard-operable, understandable, and usable at common narrow and desktop viewport sizes, including loading, error, empty, and review states.

## Mandatory Scope

- Audit and improve sign-in/session recovery, inbox, conversation detail, analysis panel, and draft editor/review interactions.
- Address semantic structure, names/labels, keyboard operation, focus visibility/order, state announcements, contrast, reflow, and understandable errors.
- Add automated accessibility checks where they provide repeatable coverage and manual keyboard/viewport verification for behavior automation cannot establish.

## Optional Improvements

- Add reusable design tokens or primitives only when they remove demonstrated accessibility inconsistencies across existing screens.

## Out of Scope

- New product features, changes to API or authorization behavior, redesign of the AI pipeline, translation/localization, full visual redesign, and formal third-party certification.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Every page and interactive region has a meaningful heading hierarchy, landmark structure, and accessible name; repeated controls identify their target message or draft where context is otherwise ambiguous. |
| FR-02 | All functionality is operable with keyboard alone, with logical tab order, visible focus, no keyboard traps, and predictable focus after route navigation, dialog/state transitions, submission errors, and recovery. |
| FR-03 | Loading, successful updates, job status, validation errors, access errors, and asynchronous failures are announced without requiring visual-only cues or repeatedly announcing unchanged content. |
| FR-04 | Text and interactive controls meet WCAG 2.2 AA contrast requirements; status meaning is not conveyed by color alone. |
| FR-05 | Pages and controls reflow at narrow viewport widths without horizontal page scrolling or lost functionality, and remain usable at browser zoom. |
| FR-06 | Form fields include visible labels and useful error association; disabled, pending, and terminal actions expose appropriate state to assistive technology. |
| FR-07 | Message/customer text and draft content remain safely rendered as text and do not introduce inaccessible or unsafe markup. |
| FR-08 | Accessibility fixes preserve existing API contracts, session security, permissions, user-visible task behavior, and responsive visual language. |

## Technical Requirements

- Prefer semantic HTML and native controls before custom ARIA behavior. ARIA supplements, but does not replace, correct native semantics.
- Keep focus management deterministic and avoid moving focus on routine polling updates.
- Use live regions selectively, with appropriate `status` versus `alert` semantics and concise announcements.
- Verify contrast against actual rendered colors, including hover, focus, disabled, error, and status styles.
- Automated checks complement keyboard and visual inspection; they do not establish screen-reader usability or WCAG conformance by themselves.
- Avoid adding a dependency unless the audit demonstrates a specific testing capability gap that cannot be covered by existing tools. If added, document and lock it.

## Data Contracts

No request, response, database, or API contract changes are in scope.

## Edge Cases and Failure Behavior

- Errors that appear after asynchronous requests must be announced and associated with the relevant region or control.
- Retry and recovery actions must be keyboard reachable and retain context about the failed operation.
- A session expiry must not strand keyboard focus in an unmounted inbox/detail control; the sign-in state remains reachable.
- Long subjects, customer names, message content, and draft text must wrap without obscuring controls or creating horizontal page scroll.
- Reduced motion preferences must not prevent access to state changes or create necessary information conveyed only by animation.

## Acceptance Criteria

- [x] The end-to-end sign-in, inbox, detail, analysis, and draft review workflow can be completed with keyboard alone using a real Chromium browser and deterministic synthetic API fixtures (FR-01, FR-02, FR-06).
- [x] Automated accessibility checks for representative pages/states report no unresolved critical/serious findings; no findings were excluded (FR-01 through FR-07).
- [ ] Manual checks cover keyboard flow, focus visibility/order, narrow viewport reflow, 200% zoom, and at least one supported screen reader/browser combination when available.
- [ ] Loading, polling, errors, form validation, and review result announcements are useful and not excessively repetitive; assistive-technology announcement behavior remains unverified (FR-03, FR-06).
- [x] Rendered text is scanned by axe and active control boundaries/focus indicators are measured against WCAG 2.2 AA targets; numeric measurements are recorded below (FR-04).
- [x] Existing frontend behavior, session/authentication tests, backend contracts, and API permissions remain unchanged; no backend/API files changed (FR-08).
- [x] Frontend lint, types, formatting, tests, and production build pass; browser accessibility regression tests are included.
- [x] Accessibility findings, verification environment, and unavailable manual checks are recorded in documentation and progress tracking.

## Test Plan

- Add component or end-to-end keyboard tests for primary navigation, filters, pagination, retry, analysis controls, editor, and review decisions.
- Check accessible names, headings, landmarks, label/error relationships, live announcements, disabled/pending states, and focus behavior.
- Run an automated accessibility scan against representative route states where supported; do not treat a clean scan as sufficient proof.
- Manually inspect keyboard flow and focus at narrow/desktop sizes and browser zoom; verify screen-reader announcement behavior for asynchronous state changes where the environment supports it.
- Run all frontend regressions. Run backend tests only if shared API behavior or authentication code is changed; such changes should normally be avoided.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Frontend quality and tests | `frontend/` | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run format:check`, `npm.cmd run test:run`, `npm.cmd run build` | All checks pass |
| Keyboard and focus audit | Browser procedure | Complete each primary workflow with keyboard only at desktop and narrow widths | No traps, lost controls, or invisible focus |
| Reflow and zoom | Browser procedure | Inspect representative pages at narrow viewport and 200% zoom | Content remains operable without horizontal page scrolling |
| Contrast and semantics | Browser/tool-assisted procedure | Check rendered contrast and representative accessible tree/scan | Targets pass or deviations are documented |

### Verification update (2026-12-01)

The browser and automated checks below are engineering evidence, not a WCAG conformance claim. The browser test uses deterministic API fixtures; it does not authenticate against Django or call an LLM.

| Area | Evidence |
| --- | --- |
| Browser automation | Playwright 1.65.1 with Chromium, run on Node.js 24.22.3/npm 11.19.1 in the official Playwright-compatible Linux container; application served from the production standalone build. |
| Keyboard workflow | Browser test completes synthetic sign-in, filter selection, pagination, conversation navigation, analysis submission and polling, draft editing, save/discard, approval, and sign-out. It asserts focus on the inbox and detail headings, analysis completion status, pagination recovery, and username after sign-out. |
| Axe scans | Sign-in, sign-in error, inbox, conversation detail, analysis/draft review, conversation-load error, and /demo; 0 axe violations in each scanned state, including 0 critical/serious findings. |
| Reflow | Browser tests at 320, 375, 768, and 1280 CSS pixels on conversation detail and /demo; no document/body horizontal overflow. |
| Browser zoom | Manually used Chrome 158.0.8127.37 at the actual 200% browser zoom setting on /demo. The single-column content and controls remained readable and no horizontal scrollbar was visible. The 200% check was not applied to the authenticated flow. |
| Contrast | Rendered active control-boundary minimum was 4.76:1. Focused textarea outline was 5.36:1 at 2px. Axe found no text-contrast violations in the scanned states. Inactive controls are excluded from WCAG 1.4.11's non-text contrast requirement; not every hover/disabled combination was manually sampled. |
| Browser accessibility tree | Native Chrome exposed the page title, main and navigation landmarks, headings, named controls, and status content. This inspection is not a screen-reader test. |
| Screen reader | Not verified. NVDA is not installed. Windows Narrator is installed, but this session's Windows browser-control host is unavailable and exposes no audio capture, so its spoken output could not be observed. Complete the procedure below before marking TASK-024 Completed. |
| Backend integration | Playwright intercepted API calls with synthetic responses. Django session cookies, real backend authorization, and database-persisted approval were not exercised in this browser session; their existing backend tests remain separate evidence. |

### Remaining manual verification

TASK-024 remains **Partially Completed** until a supported screen reader/browser pairing is tested. NVDA was not found on the development machine. Windows Narrator is present, but no speech was verified: the UI-control host was unavailable during the follow-up check. On a Windows workstation with Narrator and Chrome or Firefox (or with NVDA installed):

1. Start the frontend and backend using the setup guide; use only a synthetic support account and isolated test data.
2. With NVDA active, verify page titles and landmark/heading navigation on sign-in, inbox, detail, and /demo.
3. Verify username/password labels and associated sign-in errors; test session-expiry recovery.
4. Verify loading, analysis polling/completion/failure, draft save/discard, and review announcements; confirm polling does not repeatedly announce unchanged states.
5. Record NVDA/browser/OS versions and findings in docs/tasks/progress.md. Do not claim WCAG conformance from axe or browser tests alone.

## Documentation

Update the frontend architecture and testing guide with accessibility patterns, automated coverage, manual verification environment, and known limitations. Record defects fixed and residual findings in the progress tracker.

## Dependencies and Follow-up Tasks

TASK-019 through TASK-023 provide the pages and workflows under review. If a discovered issue requires API, authorization, or workflow changes, record it against the appropriate task rather than expanding this frontend-focused task.

## Implementation Notes

Target WCAG 2.2 AA success criteria relevant to the application, while describing results as an engineering audit rather than claiming certification. Distinguish automated findings from manual assistive-technology checks.
