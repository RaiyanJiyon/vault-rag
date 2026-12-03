# VaultRAG Frontend

React 19 + TypeScript (`strict: true`) enterprise web application built with Vite and Tailwind CSS.

## Key Capabilities

- **Cookie & CSRF Session Lifecycle** (`src/context/AuthContext.tsx`, `src/services/api.ts`):
  - Authenticates exclusively via `HttpOnly` cookies (`credentials: 'include'`) and attaches `X-CSRF-Token` from `vaultrag_csrf_token` on mutating requests — zero JWTs stored in `localStorage`.
  - Validates sessions via `/api/v1/auth/me`, refreshes transparently on `401` via `/api/v1/auth/refresh`, schedules proactive expiry refresh, and synchronizes logout across tabs.
- **Workspace Views** (`src/pages/`):
  - **Chat (`Chat.tsx`)**: Real-time SSE token streaming (`src/services/chat.ts`) with `AbortController` cleanup, top-K selector, confidence badge, refusal banners, and expandable source citations (`CitationsPanel.tsx`).
  - **Documents (`Documents.tsx`)**: Paginated document table, department filter, safe recursive status polling with backoff, drag-and-drop/keyboard-accessible upload modal (`UploadModal.tsx`), and confirmation modal (`DeleteModal.tsx`).
  - **Admin Users (`AdminUsers.tsx`)** & **Audit Trail (`AuditTrail.tsx`)**: Admin user creation/role management, paginated immutable audit event logs, redaction analytics, and compliance overview.
- **Resilience & Accessibility**:
  - Root `ErrorBoundary` (`src/components/ErrorBoundary.tsx`), keyboard-accessible modals (`role="dialog"`, `Escape` handling), `aria-live="polite"` chat log, and Nginx production security headers + CSP ([nginx.conf](nginx.conf)).

## Local Commands

For local development, start the backend on `127.0.0.1:8001` first. Install Node.js and pnpm, then run from `frontend/`:

```bash
pnpm install --frozen-lockfile
pnpm dev          # Start Vite dev server (http://localhost:5173)
pnpm lint         # Run ESLint
pnpm format:check # Verify Prettier formatting
pnpm test         # Run Vitest + React Testing Library suite
pnpm build        # Run strict `tsc -b` + Vite production bundle
```
