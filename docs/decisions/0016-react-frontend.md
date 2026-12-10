# 0016: A React frontend

**Status:** decided, 2026-12-10 (V17).

**Need:** reviewers asked for a screen built from components, designed around the user's steps. Streamlit reran the whole script on every click: there was no live progress per file, no dialogs, no drawer, and the layout was hard to control. The API (0015, 0017) now does all the work, so the screen only has to show it.

**Considered:**
- **React + TypeScript with Vite:** the common choice, so reviewers can read it. It is a static build that nginx can serve (V20), with fast dev reloads and a dev proxy for `/api`.
- **Next.js:** brings server rendering and its own server, which the app doesn't need. The API is the only server.
- **Keep Streamlit and call the API from it:** it would still rerun the whole script on every click, and the reviewers' point would stand.

**Decided:**
- **Stack (exact versions in `web/package.json`):**
  - Vite 8, React 19 and TypeScript (strict, `noUncheckedIndexedAccess`);
  - TanStack Query for server state;
  - Tailwind CSS 4;
  - Radix primitives (`radix-ui`) for dialogs, the drawer and the confirm step;
  - lucide icons;
  - Vitest with Testing Library and MSW for tests;
  - ESLint and Prettier.
- **TypeScript is pinned at 5.9.3, not the newest (7.x).** `openapi-typescript` 7.13 needs `typescript ^5`, and `typescript-eslint` 8.75 needs `<6.1`. 5.9.3 is the newest version both accept.
- **UI components written in the shadcn/ui style, by hand.** Button, badge, card, alert, dialog, confirm and skeleton are small files in `web/src/components/ui/`, built on Radix with `class-variance-authority`, as shadcn's generator would write them. Writing them by hand keeps exact versions and only the parts used, with no generator step to repeat.
- **API types are generated, never written.** `npm run gen:api` turns `docs/openapi.json` into `src/api/schema.d.ts`. `src/api/types.ts` only gives names to the generated shapes. `npm run check:api` fails if the file is stale, and it runs in `npm run check`.
- **One small client** (`src/api/client.ts`):
  - It adds `X-Session-ID` and reads the one error shape into a typed `ApiError`.
  - A 410 tells the session code to start a new session.
  - A `busy` 409 on a change is tried once more after 0.8 s, quietly.
  - `src/api/sse.ts` reads Server-Sent Events from a `fetch` POST.
- **The server's state is the truth.** Every change returns the whole state, which replaces the cached one. Score cards that arrive during an upload are shown until its `done` state replaces them.
- **Same origin.** In development Vite passes `/api` to the API; in Docker nginx will (V20). No CORS, no wildcard.
- **Text from files is shown as text.** React escapes it. `dangerouslySetInnerHTML` is banned by an ESLint rule, and V18's Markdown will have raw HTML off.
- **Features in folders:** `session`, `state`, `upload`, `fit`, `files` (chat in V18), each with its components and hooks. The `api` layer is the only code that calls `fetch`.

**What it limits:**
- **Two things to build and run** (Python and Node) instead of one; the README and compose file cover both.
- **TypeScript stays on 5.x** until `openapi-typescript` and `typescript-eslint` support newer versions.
- **Hand-written UI parts don't update themselves** when shadcn/ui changes. They are small, and they are ours.

**Added in V19: browser tests.**
- **Playwright with axe** (`web/e2e/`, `npm run e2e`) runs the screen against the real API on fake models (`tests/e2e_server.py`), at 1280 and 390 px wide. It starts both servers itself, on their own ports (8011, 5174).
- **It uses the installed Chrome** (`channel: 'chrome'`), so no browser is downloaded. A machine without Chrome (most CI images) needs `npx playwright install chromium` and the `channel` line removed.
- **The test API has one extra, test-only route,** `POST /api/v1/e2e/limits`. It is added by `tests/e2e_server.py` and never by `api/main.py`, and it is hidden from the schema, so the real app can't reach it.
- **Lighthouse** (`npm run lighthouse`) builds the app and audits accessibility with `vite preview`. It needs a running API and fails below 95.
