# Frontend

Next.js 16 (App Router) + React 19 + TypeScript. No component library: the UI is
built from hand-written CSS tokens in `app/globals.css`.

## Run

```bash
npm ci
npm run dev            # http://127.0.0.1:3000
```

The backend must be running on `:8000`. Local defaults already match it, so
`.env.local` is optional:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
NEXT_PUBLIC_API_KEY=dev_api_key_jev_ikf_2026
```

All three are public build-time values; never put a real secret in a `NEXT_PUBLIC_`
variable.

## Scripts

| Command | Purpose |
|---|---|
| `npm run dev` | Development server (Turbopack) |
| `npm run build` | Production build |
| `npm start` | Serve the production build |
| `npm run lint` | ESLint |
| `npm test` | `node --test` over `lib/**/*.test.ts` |
| `npx tsc --noEmit` | Type check |

**Do not run `next build` while `next dev` is running.** Both write `.next`; the
build corrupts the dev server's module graph and `/app` starts returning 500 with
Turbopack “Next.js package not found” panics. Stop dev, build, then restart.

## Structure

```
app/            layout, landing page, console (/app), not-found, globals.css
components/
  landing/      marketing sections
  research/     form, dashboard, report, knowledge graph, evaluation, memory
  panels/       settings, about
  layout/       sidebar
  ui/           footer, small shared primitives
lib/            api client, socket hook, timeline, PDF writer, sanitize, stores
```

## Theming

`app/globals.css` is the single source of truth. Both themes are defined as token
blocks (`:root` and `[data-theme="dark"]`); components consume variables such as
`--bg-card`, `--text-primary` and `--accent` rather than literal colours.

The palette is black, Prussian blue (`#14213d`), orange (`#fca311`), alabaster grey
(`#e5e5e5`) and white. Orange carries fills, borders and icons; text that must meet
AA contrast on white uses Prussian blue (`--accent-ink`) instead. Fonts are IBM Plex
Sans and IBM Plex Mono, loaded in `app/layout.tsx`.

Full rules: [../docs/DESIGN.md](../docs/DESIGN.md).
