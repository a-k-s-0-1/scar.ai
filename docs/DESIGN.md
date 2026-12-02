# Design System: Self-Correcting Research Agent MVP V1

> **Status:** Canonical design system. Tokens live in `frontend/app/globals.css`.
> Project state: [STATUS.md](STATUS.md).

## 1. Design Philosophy

### Core Principles

**1. Clarity First**
- Every interaction should be obvious
- Users should understand what's happening at all times
- Real-time progress, no waiting in the dark

**2. Deep Work Aesthetic**
- Professional, focused feel
- Minimal distraction
- Supports long research sessions
- Dark mode as primary (eyesight protection)

**3. Data-Centric**
- Visualizations support understanding, not decoration
- Every UI element shows something meaningful
- Evidence and sources always visible

**4. Responsive & Accessible**
- Works on desktop, tablet (mobile secondary)
- High contrast for readability
- Keyboard navigation supported
- WCAG 2.1 AA compliant

---

## 2. Color Palette

Five colours, no gradients. Semantic states are expressed with these colours plus
contrast, icons and labels. Full token definitions live in `frontend/app/globals.css`.

### Core colours

| Role | Light | Dark |
|---|---|---|
| Background | `#ffffff` white | `#000000` black |
| Elevated surface, sidebar | `#ffffff` white | `#14213d` Prussian blue |
| Border | `#e5e5e5` alabaster | alabaster at 18% |
| Primary text | `#000000` black | `#ffffff` white |
| Secondary text | `#14213d` Prussian blue | `#e5e5e5` alabaster |
| Muted text | Prussian blue at 68% | alabaster at 68% |
| Accent fill | `#fca311` orange | `#fca311` orange |
| Accent text/link | `#14213d` Prussian blue | `#fca311` orange |
| Text on accent | `#000000` black | `#000000` black |

### Contrast rules

- Orange text never sits on white (2.0:1). Use `--accent-ink` for text; orange is
  reserved for fills, borders, icons and the hero path animation.
- Black on orange is 10.4:1; white on Prussian blue is 15.8:1.
- Light: text 21:1, accent-ink 11.6:1, muted 4.8:1. Dark: text 21:1, accent 10.4:1.
- Status resolves to palette roles: Prussian/white for ok and info, orange for
  warning, black/white for danger.

### Tokens

`--bg-primary`, `--bg-card`, `--bg-subtle`, `--border`, `--text-primary`,
`--text-secondary`, `--text-muted`, `--accent`, `--accent-ink`, `--on-accent`,
`--accent-soft`, `--focus-ring`, `--chart-1..5`, plus the `--code-*` terminal tokens.
Components consume variables, never literal colours.

### Deprecated

The earlier violet system (pale orchid `#FBF1FF`, thistle `#E3D0EA`, amethyst
`#9B71B2`, dark purple `#3A1C36`), all gradients, glows and the dithered noise
footer were removed.

## 3. Typography

### Font Family

```css
/* UI: IBM Plex Sans */
font-family: var(--font-plex-sans), "IBM Plex Sans", -apple-system, "Segoe UI", sans-serif;

/* Mono: IBM Plex Mono for metrics, code and timestamps */
font-family: var(--font-plex-mono), "IBM Plex Mono", "Courier New", monospace;
```

Loaded with `next/font/google` in `frontend/app/layout.tsx`, exposed as
`--font-plex-sans` and `--font-plex-mono`. Do not reintroduce Inter or Fira Code.

### Font Sizes & Weights

| Usage | Size | Weight | Line Height | Tailwind Class |
|-------|------|--------|------------|---|
| Page Title | 2.25rem (36px) | 700 | 1.2 | `text-4xl font-bold` |
| Section Header | 1.875rem (30px) | 700 | 1.2 | `text-3xl font-bold` |
| Subsection | 1.5rem (24px) | 600 | 1.3 | `text-2xl font-semibold` |
| Card Title | 1.125rem (18px) | 600 | 1.3 | `text-lg font-semibold` |
| Body Text | 1rem (16px) | 400 | 1.5 | `text-base leading-relaxed` |
| Small Label | 0.875rem (14px) | 500 | 1.4 | `text-sm font-medium` |
| Tiny | 0.75rem (12px) | 500 | 1.3 | `text-xs font-medium` |
| Code | 0.875rem (14px) | 400 | 1.4 | `font-mono text-sm` |

### Font Rendering

```css
/* Ensure crisp text rendering */
-webkit-font-smoothing: antialiased;
-moz-osx-font-smoothing: grayscale;
font-feature-settings: "kern" 1;
```

---

## 4. Spacing Scale

```
2px   → 0.125rem  (spacing-0.5)
4px   → 0.25rem   (spacing-1)
8px   → 0.5rem    (spacing-2)
12px  → 0.75rem   (spacing-3)
16px  → 1rem      (spacing-4)
24px  → 1.5rem    (spacing-6)
32px  → 2rem      (spacing-8)
48px  → 3rem      (spacing-12)
64px  → 4rem      (spacing-16)
```

### Padding Defaults

```
Button:     px-4 py-2.5 (16px x 10px)
Card:       p-6 (24px all sides)
Section:    py-8 px-6 (32px vertical, 24px horizontal)
```

### Margin Defaults

```
Between sections:   mb-12 (48px)
Between components: mb-6 (24px)
Between items:      mb-4 (16px)
```

---

## 5. Border & Radius

### Border Radius

```
Sharp edges:        rounded-none (0px)
Button/Small:       rounded-lg (8px)
Card/Medium:        rounded-lg (8px)
Large surfaces:     rounded-xl (12px)
Full rounded:       rounded-full (999px)
```

### Border Widths

```
Thin:       border (1px)
Medium:     border-2 (2px)
Thick:      border-4 (4px)
```

### Border Colors

```
Subtle:     border-slate-700
Active:     border-blue-500
Success:    border-emerald-500
Error:      border-red-500
```

---

## 6. Shadows & Elevation

### Shadow Levels

```css
/* Subtle elevation for interactive elements */
.shadow-sm {
  box-shadow: 0 1px 2px 0 rgba(0, 0, 0, 0.05);
}

/* Cards and dialogs */
.shadow-md {
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
}

/* Modals, dropdowns */
.shadow-lg {
  box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.2);
}

/* Floating elements (floating action buttons) */
.shadow-xl {
  box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.2);
}
```

---

## 7. Component Specifications

### 7.1 Header

```
Height: 64px (4rem)
Background: slate-900
Border-bottom: 1px solid slate-700
Padding: px-6

Contents:
- Logo (24x24px, left-aligned)
- Title (text-lg font-semibold, left-aligned)
- User profile / Settings (right-aligned)

Implementation:
<header className="flex h-16 items-center justify-between bg-slate-900 border-b border-slate-700 px-6">
  <div className="flex items-center gap-3">
    <Logo size={24} />
    <h1 className="text-lg font-semibold">Self-Correcting Research</h1>
  </div>
  <UserMenu />
</header>
```

### 7.2 Buttons

#### Primary Button (Call-to-action)

```
Background: bg-blue-600
Hover: bg-blue-700
Active: bg-blue-800
Text: text-white font-semibold
Padding: px-6 py-2.5
Radius: rounded-lg
Border: 1px border-blue-500 (subtle)
Transition: bg-color 200ms ease-in-out

Tailwind:
className="px-6 py-2.5 bg-blue-600 hover:bg-blue-700 active:bg-blue-800 text-white font-semibold rounded-lg border border-blue-500 transition-colors duration-200"
```

#### Secondary Button (Alternative)

```
Background: bg-slate-800
Hover: bg-slate-700
Text: text-slate-100
Padding: px-6 py-2.5
Radius: rounded-lg
Border: 1px border-slate-600

Tailwind:
className="px-6 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold rounded-lg border border-slate-600"
```

#### Icon Button

```
Size: 40x40px
Background: bg-slate-800 (optional)
Hover: bg-slate-700
Padding: p-2
Radius: rounded-lg

Tailwind:
className="p-2 hover:bg-slate-700 rounded-lg transition-colors"
```

### 7.3 Input Fields

```
Background: bg-slate-800
Border: 1px solid border-slate-600
Border-focus: 2px solid border-blue-500
Text: text-slate-100
Placeholder: placeholder-slate-500
Padding: px-4 py-2.5
Radius: rounded-lg
Transition: all 200ms ease-in-out

Tailwind:
className="w-full px-4 py-2.5 bg-slate-800 border border-slate-600 text-slate-100 placeholder-slate-500 rounded-lg focus:border-2 focus:border-blue-500 focus:outline-none transition-all"
```

### 7.4 Cards

```
Background: bg-slate-800
Border: 1px border-slate-700
Padding: p-6
Radius: rounded-lg
Shadow: shadow-sm

Tailwind:
className="bg-slate-800 border border-slate-700 p-6 rounded-lg shadow-sm"
```

### 7.5 Progress Bars

```
Height: 8px
Background: bg-slate-700
Filled: bg-blue-500
Radius: rounded-full
Transition: width 300ms ease-out

Tailwind:
className="w-full h-2 bg-slate-700 rounded-full overflow-hidden">
  <div className="h-full bg-blue-500 rounded-full transition-all duration-300" />
</div>
```

### 7.6 Badges & Status Indicators

#### High Confidence

```
Background: bg-emerald-900/30
Border: border-emerald-700
Text: text-emerald-200
Padding: px-3 py-1
Radius: rounded-full
Font-size: text-xs font-medium
```

#### Medium Confidence

```
Background: bg-amber-900/30
Border: border-amber-700
Text: text-amber-200
```

#### Low Confidence

```
Background: bg-red-900/30
Border: border-red-700
Text: text-red-200
```

---

## 8. Layout Patterns

### Main Layout (with sidebar)

```tsx
<div className="flex h-screen bg-slate-950">
  {/* Sidebar (optional) */}
  <aside className="w-64 bg-slate-900 border-r border-slate-700 p-6 overflow-y-auto">
    {/* Navigation */}
  </aside>
  
  {/* Main content */}
  <main className="flex-1 overflow-y-auto">
    {/* Header */}
    {/* Content */}
  </main>
</div>
```

### Card Grid

```tsx
<div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
  <Card />
  <Card />
  <Card />
</div>
```

### Full-Width Section

```tsx
<section className="py-12 px-6 max-w-7xl mx-auto">
  <h2 className="text-3xl font-bold mb-8">Section Title</h2>
  <div className="space-y-6">
    {/* Content */}
  </div>
</section>
```

---

## 9. Interactive States

### Hover Effects

```
Buttons:     brightness increase + slight lift (shadow)
Cards:       slight background brighten
Links:       text underline + color change
```

### Active/Selected States

```
Buttons:     darker background
Tabs:        border-bottom blue + bold text
Links:       text color change to blue
```

### Disabled States

```
Opacity:     opacity-50
Cursor:      cursor-not-allowed
Colors:      text-slate-500 (dimmed)
No hover:    no background change
```

### Focus States (Accessibility)

```
All interactive:    2px solid blue-500 ring
Inputs:            border-2 border-blue-500 outline-none
Buttons:           ring-2 ring-blue-500 ring-offset-2 ring-offset-slate-900
```

---

## 10. Dark Mode Strategy

Light and dark are both first-class and share one token set. Light is the default;
dark is applied as `data-theme="dark"` by the pre-paint bootstrap script, and
`system` resolves to either at load and when the OS preference changes.

### Colour hierarchy

| Role | Light | Dark |
|---|---|---|
| Background | white | black |
| Surface / cards | white | Prussian blue `#14213d` |
| Borders | alabaster `#e5e5e5` | alabaster at 18% |
| Primary ink | black | white |
| Secondary ink | Prussian blue | alabaster |
| Accent | orange `#fca311` | orange `#fca311` |

The old slate palette (slate-950/900/800/700/100/400/500) is gone. Dark mode is not
a V1.1 enhancement any more; it ships and is tested in both themes.

---

## 11. Animations & Transitions

### Entrance Animations

```css
/* Fade in */
@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

/* Slide up */
@keyframes slideUp {
  from {
    opacity: 0;
    transform: translateY(16px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* Scale in */
@keyframes scaleIn {
  from {
    opacity: 0;
    transform: scale(0.95);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}
```

### Transition Durations

```
Fast interactions:    200ms
Standard:             300ms
Slow transitions:     500ms
Slow animations:      800ms
```

### Usage

```tsx
{/* Fade in on mount */}
<div className="animate-fade-in">Content</div>

{/* Slide up on appear */}
<div className="animate-slide-up">Content</div>

{/* Smooth color transitions */}
<button className="transition-colors duration-200 hover:bg-slate-700">
  Click me
</button>
```

---

## 12. Responsive Design

### Breakpoints (Tailwind)

```
sm: 640px   (tablets)
md: 768px   (small desktop)
lg: 1024px  (desktop)
xl: 1280px  (large desktop)
2xl: 1536px (extra large)
```

### Mobile-First Approach

```tsx
{/* Stack on mobile, grid on desktop */}
<div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
  {/* Cards */}
</div>

{/* Hide on mobile, show on desktop */}
<aside className="hidden lg:block">
  {/* Sidebar */}
</aside>
```

### Touch-Friendly Design

```
Minimum tap target: 44x44px
Padding around buttons: 8px
No hover-only interactions
Clear visual feedback
```

---

## 13. Page Templates

### Template 1: Research Form (Home)

```
┌─────────────────────────────────────┐
│          HEADER (64px)              │
├─────────────────────────────────────┤
│                                     │
│   Welcome to Research Agent         │
│                                     │
│   ┌───────────────────────────┐    │
│   │ Enter research question:  │    │
│   │ [                       ] │    │
│   │                           │    │
│   │ [Advanced Options ▼]      │    │
│   │                           │    │
│   │        [Start Research]   │    │
│   └───────────────────────────┘    │
│                                     │
│   Recent research                   │
│   ┌────────────┐ ┌────────────┐   │
│   │ Question 1 │ │ Question 2 │   │
│   └────────────┘ └────────────┘   │
│                                     │
└─────────────────────────────────────┘
```

### Template 2: Research Session (Progress)

```
┌─────────────────────────────────────┐
│          HEADER (64px)              │
├─────────────────────────────────────┤
│                                     │
│ Research Progress        [Stop]     │
│                                     │
│ ┌─────────────────────────────────┐ │
│ │ Iteration 3/8                   │ │
│ │                                 │ │
│ │ Current step: Extracting claims │ │
│ │ ███████░░░░░░░░░░░░░ 35%       │ │
│ │                                 │ │
│ │ Sources: 14  Claims: 32         │ │
│ │ Time: 2:45 / 10:00              │ │
│ └─────────────────────────────────┘ │
│                                     │
│ Knowledge Graph:                    │
│ ┌─────────────────────────────────┐ │
│ │          o                      │ │
│ │         /|\                     │ │
│ │        o-+-o                    │ │
│ │       / | \                     │ │
│ │      o  o  o                    │ │
│ └─────────────────────────────────┘ │
│                                     │
│ Recent claims:                      │
│ • Biomass can reduce coal use      │ │
│ • Economic viability unclear       │ │
│                                     │
└─────────────────────────────────────┘
```

### Template 3: Final Report

```
┌─────────────────────────────────────┐
│          HEADER (64px)              │
├─────────────────────────────────────┤
│                                     │
│ [Report] [Knowledge] [Contradictions]
│                                     │
│ Research Question                   │
│                                     │
│ ┌─────────────────────────────────┐ │
│ │ EXECUTIVE SUMMARY               │ │
│ │                                 │ │
│ │ Based on 18 sources, this       │ │
│ │ report finds that...            │ │
│ └─────────────────────────────────┘ │
│                                     │
│ EVIDENCE TABLE                      │
│ ┌────────────────────────────────┐ │
│ │ Claim | Source | Confidence    │ │
│ ├────────────────────────────────┤ │
│ │ ...  | ...    | High           │ │
│ │ ...  | ...    | Medium         │ │
│ └────────────────────────────────┘ │
│                                     │
│ [Export JSON] [Export HTML] [Share] │
│                                     │
└─────────────────────────────────────┘
```

---

## 14. Accessibility

### WCAG 2.1 AA Compliance

1. **Contrast Ratio**: All text meets 4.5:1 (normal) / 3:1 (large)
   - Text on background: verified
   - UI components: verified
   
2. **Keyboard Navigation**:
   - Tab order logical
   - Focus indicators visible (blue ring)
   - No keyboard traps

3. **Screen Readers**:
   - Semantic HTML (`<button>`, `<form>`, `<nav>`)
   - ARIA labels where needed
   - Form labels associated

4. **Motion**:
   - Animations respectful of `prefers-reduced-motion`
   - No auto-playing video/audio

### Implementation

```tsx
// Keyboard accessible button
<button
  onClick={handleClick}
  className="focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
  aria-label="Submit research question"
>
  Submit
</button>

// Reduced motion support
<div className="motion-safe:animate-slide-up">
  Content animates on devices that support it
</div>

// Form labels
<label htmlFor="question" className="block text-sm font-medium">
  Research Question
</label>
<input
  id="question"
  type="text"
  aria-describedby="question-help"
/>
<p id="question-help" className="text-xs text-slate-500">
  Ask a clear, specific question for best results
</p>
```

---

## 15. Icon Set

### Icons Used (Heroicons)

```
Search:             MagnifyingGlassIcon
Settings:           Cog6ToothIcon
Menu:               Bars3Icon
Close:              XMarkIcon
Check:              CheckIcon
Clock:              ClockIcon
Lightning:          BoltIcon
Error:              ExclamationCircleIcon
Info:               InformationCircleIcon
Link:               LinkIcon
Download:           ArrowDownTrayIcon
Share:              ShareIcon
```

### Icon Sizing

```
Tiny (16px):   used in labels
Small (20px):  inline with text
Medium (24px): standalone button icons
Large (32px):  prominent actions
```

---

## 16. Tailwind v4 (CSS-first)

There is no `tailwind.config.js` and no `components.json`. Tailwind v4 is imported at
the top of `frontend/app/globals.css`, and every design token is a plain CSS custom
property in `:root` and `[data-theme="dark"]`.

Add or change a token in those blocks rather than creating a config file. Utilities
used by components (`.card`, `.btn-primary`, `.mono-num`, `.animate-fade-in-up`,
`.sidebar`, `.nav-item`) are defined in the same stylesheet.

---

## 17. Brand and icon

- Wordmark: the path-drawn `SCAR` mark in the hero, stroked in `var(--accent)`.
- Icon: `frontend/app/icon.svg` — Prussian blue rounded square, orange sparkle, white
  accent dot. Flat fills only; no gradients.
- Clearspace: at least the width of the sparkle on every side; minimum 24 px.
- Do not reintroduce the old violet gradient icon.

---

## 18. Component library

None. The UI is hand-built from semantic CSS classes plus React components; adding
shadcn/ui or Radix would introduce a dependency and a second styling system.

```
components/
├── landing/   marketing sections (hero, pipeline, comparison, FAQ, footer)
├── research/  form, dashboard, report, knowledge graph, evaluation, memory
├── panels/    settings, about
├── layout/    sidebar
└── ui/        site footer and small shared primitives
```

Shared behaviour lives in `frontend/lib/` (`api`, `useResearchSocket`, `timeline`,
`pdf`, `sanitize`, `sessionStore`, `preferences`).

---

## 19. Tokens in practice

```css
:root {
  --bg-primary: #ffffff;
  --bg-card: #ffffff;
  --bg-subtle: #f5f5f5;
  --border: #e5e5e5;
  --text-primary: #000000;
  --text-secondary: #14213d;
  --accent: #fca311;
  --accent-ink: #14213d;
  --on-accent: #000000;
}

[data-theme="dark"] {
  --bg-primary: #000000;
  --bg-card: #14213d;
  --border: rgba(229, 229, 229, 0.18);
  --text-primary: #ffffff;
  --text-secondary: #e5e5e5;
  --accent: #fca311;
  --accent-ink: #fca311;
}
```

Theme selection is `light | dark | system`, applied as `data-theme` by the pre-paint
bootstrap script in `app/layout.tsx`; there is no `prefers-color-scheme` media query in
component CSS. Motion uses the `--duration-*` / `--ease-standard` tokens and is
disabled wholesale under `prefers-reduced-motion`.

---

## 20. Design System Documentation

### For Team Reference

This design system should be referenced when:
- Creating new components
- Updating existing components
- Designing new features
- Reviewing pull requests

### Updates to Design System

Any changes to colors, spacing, or component specs must be:
1. Documented in this file
2. Reviewed by design/dev leads
3. Applied consistently across codebase
4. Tested for accessibility

---

## Quick Reference Checklist

Before deploying a new page/component:

- [ ] Uses colors from the palette (no custom hex values)
- [ ] Text contrast ≥4.5:1 (WCAG AA)
- [ ] Spacing uses the defined scale
- [ ] Buttons follow button specs (padding, radius, colors)
- [ ] Forms use Input component
- [ ] Cards use Card component
- [ ] Responsive breakpoints applied
- [ ] Focus states visible (ring)
- [ ] Hover states appropriate
- [ ] Icons from approved set
- [ ] Typography follows hierarchy
- [ ] No placeholder text in production
- [ ] Loading states defined
- [ ] Error states defined
- [ ] Success states defined

---

**Document Version:** 1.0  
**Last Updated:** September 26, 2026  
**Owner:** MASTER  
**Status:** Ready for Implementation  
**Design Lead:** TBD  
**Figma File:** TBD (to be created during design phase)
