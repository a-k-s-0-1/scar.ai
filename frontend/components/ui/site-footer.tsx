"use client";

import { useState, type CSSProperties, type FormEvent, type ReactNode } from "react";

export type FooterLink = { label: string; href: string };
export type FooterColumn = { title: string; links: FooterLink[] };
export type FooterSocial = { label: string; href: string; icon: ReactNode };

export type SiteFooterProps = {
    brand?: string;
    /** Where the wordmark links to. */
    brandHref?: string;
    tagline?: string;
    columns?: FooterColumn[];
    socials?: FooterSocial[];
    legal?: FooterLink[];
    copyright?: string;
    /** Link to your real status page, shown with a green dot. Off unless you pass one. */
    status?: FooterLink | null;
    /** Colour of focus outlines inside the footer. */
    accent?: string;
    /** Called with the email address. Resolve to show the success message. */
    onSubscribe?: (email: string) => void | Promise<void>;
};

const icon = (d: string) => (
    <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden="true"><path d={d} /></svg>
);

const DEFAULT_SOCIALS: FooterSocial[] = [
    { label: "GitHub", href: "https://github.com/a-k-s-0-1/scar.ai", icon: icon("M12 .5a11.5 11.5 0 0 0-3.64 22.41c.58.1.79-.25.79-.56v-2.2c-3.2.7-3.88-1.37-3.88-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.7 1.26 3.36.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.28 1.19-3.09-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.77 0c2.2-1.49 3.17-1.18 3.17-1.18.63 1.59.23 2.76.11 3.05.74.81 1.19 1.83 1.19 3.09 0 4.42-2.7 5.39-5.26 5.68.41.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 12 .5") },
    { label: "X", href: "https://x.com", icon: icon("M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z") },
    { label: "LinkedIn", href: "https://linkedin.com", icon: icon("M20.45 20.45h-3.55v-5.57c0-1.33-.02-3.04-1.85-3.04-1.86 0-2.14 1.45-2.14 2.95v5.66H9.36V9h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28zM5.34 7.43a2.06 2.06 0 1 1 0-4.12 2.06 2.06 0 0 1 0 4.12zM7.12 20.45H3.56V9h3.56v11.45zM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.73C24 .77 23.2 0 22.22 0z") },
];

const DEFAULT_COLUMNS: FooterColumn[] = [
    {
        title: "Platform",
        links: [
            { label: "Research console", href: "/app" },
            { label: "Pipeline visualizer", href: "#pipeline" },
            { label: "Benchmark comparison", href: "#comparison" },
            { label: "Self-hosting guide", href: "#self-hosting" },
        ],
    },
    {
        title: "Architecture",
        links: [
            { label: "JEV policy engine", href: "#architecture" },
            { label: "Iterative Knowledge Fusion", href: "#pipeline" },
            { label: "Contradiction resolver", href: "#architecture" },
            { label: "Multi-model router", href: "#architecture" },
        ],
    },
    {
        title: "Resources",
        links: [
            { label: "System architecture", href: "#architecture" },
            { label: "FAQ", href: "#faq" },
            { label: "API documentation", href: "/app" },
            { label: "GitHub repository", href: "https://github.com/a-k-s-0-1/scar.ai" },
        ],
    },
];

const DEFAULT_LEGAL: FooterLink[] = [
    { label: "MIT license", href: "https://opensource.org/licenses/MIT" },
    { label: "Security and privacy", href: "#faq" },
    { label: "Reproducibility", href: "#architecture" },
];

const focus = "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--df-accent)]";
const coarse = "[@media(pointer:coarse)]:inline-flex [@media(pointer:coarse)]:min-h-11 [@media(pointer:coarse)]:items-center";

export default function SiteFooter({
    brand = "SCAR",
    brandHref = "/",
    tagline = "Self-Correcting Agent for Research. Iterative Knowledge Fusion and autonomous verification.",
    columns = DEFAULT_COLUMNS,
    socials = DEFAULT_SOCIALS,
    legal = DEFAULT_LEGAL,
    copyright = `© ${new Date().getFullYear()} SCAR. Open source autonomous research agent.`,
    status = { label: "All systems operational", href: "/app" },
    accent = "var(--accent)",
    onSubscribe,
}: SiteFooterProps) {
    const [email, setEmail] = useState("");
    const [state, setState] = useState<"idle" | "sending" | "done" | "error">("idle");

    const submit = async (e: FormEvent) => {
        e.preventDefault();
        setState("sending");
        try {
            await onSubscribe?.(email);
            setState("done");
            setEmail("");
        } catch {
            setState("error");
        }
    };

    return (
        <footer
            className="border-t border-[var(--border)] bg-[var(--bg-primary)] text-[var(--text-primary)]"
            style={{ "--df-accent": accent } as CSSProperties}
        >
            <div className="mx-auto grid max-w-6xl grid-cols-2 gap-x-6 gap-y-12 px-6 pb-16 pt-16 sm:gap-x-10 sm:px-8 md:grid-cols-[minmax(0,1.6fr)_repeat(3,minmax(0,1fr))]">
                <div className="col-span-2 md:col-span-1">
                    <a href={brandHref} className={`rounded-sm text-base font-semibold tracking-tight text-[var(--text-primary)] ${focus}`}>{brand}</a>
                    <p className="mt-3 max-w-xs text-sm leading-relaxed text-[var(--text-secondary)]">{tagline}</p>

                    <form className="mt-8 max-w-sm" onSubmit={submit}>
                        <label htmlFor="df-email" className="block text-sm font-medium text-[var(--text-primary)]">Get SCAR updates and research releases</label>
                        <div className="mt-2 flex gap-2">
                            <input
                                id="df-email"
                                type="email"
                                required
                                autoComplete="email"
                                suppressHydrationWarning
                                value={email}
                                onChange={(e) => { setEmail(e.target.value); setState("idle"); }}
                                placeholder="researcher@lab.org"
                                className="h-10 min-w-0 flex-1 rounded-md border border-[var(--border)] bg-transparent px-3 text-sm text-[var(--text-primary)] placeholder-[var(--text-muted)] transition-colors focus:border-[var(--df-accent)] focus:outline focus:outline-2 focus:outline-offset-0 focus:outline-[var(--df-accent)] [@media(pointer:coarse)]:h-11"
                            />
                            <button
                                disabled={state === "sending"}
                                className={`h-10 shrink-0 rounded-md bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--on-accent)] transition hover:bg-[var(--accent-hover)] disabled:opacity-60 ${focus} [@media(pointer:coarse)]:h-11`}
                            >
                                {state === "sending" ? "Subscribing…" : "Subscribe"}
                            </button>
                        </div>
                        <p role="status" className="mt-2 min-h-5 text-sm text-[var(--text-muted)]">
                            {state === "done" && "Subscribed. You'll receive SCAR release notes."}
                            {state === "error" && "That didn't go through. Please try again."}
                        </p>
                    </form>
                </div>

                {columns.map((col) => (
                    <nav key={col.title} aria-label={col.title}>
                        <p className="text-sm font-semibold text-[var(--text-primary)]">{col.title}</p>
                        <ul className="mt-4 space-y-3 [@media(pointer:coarse)]:space-y-0">
                            {col.links.map((l) => (
                                <li key={l.label}>
                                    <a href={l.href} className={`rounded-sm text-sm text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] ${focus} ${coarse}`}>{l.label}</a>
                                </li>
                            ))}
                        </ul>
                    </nav>
                ))}
            </div>

            <div className="border-t border-[var(--border)]">
                <div className="mx-auto flex max-w-6xl flex-col gap-4 px-6 py-5 text-sm text-[var(--text-muted)] sm:flex-row sm:items-center sm:justify-between sm:px-8">
                    <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
                        <p suppressHydrationWarning>{copyright}</p>
                        {legal.map((l) => (
                            <a key={l.label} href={l.href} className={`rounded-sm transition-colors hover:text-[var(--text-primary)] ${focus} ${coarse}`}>{l.label}</a>
                        ))}
                        {status && (
                            <a href={status.href} className={`inline-flex items-center gap-2 rounded-sm transition-colors hover:text-[var(--text-primary)] ${focus} ${coarse}`}>
                                <span className="h-1.5 w-1.5 rounded-full bg-[var(--ok)]" aria-hidden="true" />
                                {status.label}
                            </a>
                        )}
                    </div>
                    <div className="-mr-2 flex items-center gap-1">
                        {socials.map((s) => (
                            <a
                                key={s.label}
                                href={s.href}
                                aria-label={s.label}
                                className={`grid h-9 w-9 place-items-center rounded-md transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] ${focus} [@media(pointer:coarse)]:h-11 [@media(pointer:coarse)]:w-11`}
                            >
                                {s.icon}
                            </a>
                        ))}
                        <span className="mx-2 h-4 w-px bg-[var(--border)]" aria-hidden="true" />
                        <button type="button" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })} className={`inline-flex items-center gap-1.5 rounded-sm px-1 transition-colors hover:text-[var(--text-primary)] ${focus} ${coarse}`}>
                            Back to top
                            <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6" /></svg>
                        </button>
                    </div>
                </div>
            </div>
        </footer>
    );
}

export { SiteFooter };
