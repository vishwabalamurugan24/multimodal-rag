import { ArrowRight } from 'lucide-react';

export default function LandingPage({ onGetStarted, onSignIn }) {
  return (
    <div className="min-h-screen flex flex-col bg-light-surface text-light-on-surface font-body">
      <header className="sticky top-0 z-30 bg-light-surface-container-lowest border-b border-light-outline-variant px-page-margin py-gutter-md">
        <div className="max-w-6xl mx-auto flex items-center justify-between gap-gutter-lg">
          <div className="flex items-center gap-gutter-sm">
            <span className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-primary text-light-on-primary">
              <span className="material-symbols-outlined text-title-lg" aria-hidden="true">auto_stories</span>
            </span>
            <span className="font-headline text-headline-sm text-light-on-surface">FolioMind</span>
          </div>
          <div className="flex items-center gap-gutter-md">
            <button type="button" onClick={onSignIn} className="font-label text-label-lg text-light-on-surface-variant hover:text-light-on-surface px-gutter-md py-gutter-xs">
              Sign in
            </button>
            <button type="button" onClick={onGetStarted} className="inline-flex items-center justify-center px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors">
              <span className="font-label text-label-lg">Get Started</span>
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        <section className="max-w-6xl mx-auto px-page-margin py-section grid grid-cols-1 lg:grid-cols-12 gap-gutter-xl items-center">
          <div className="lg:col-span-7 flex flex-col gap-gutter-lg">
            <h1 className="font-display text-display-lg-mobile md:text-display-lg text-light-on-surface text-balance">
              Ask complex questions across PDFs, charts, and scanned documents
            </h1>
            <p className="font-body text-body-lg text-light-on-surface-variant max-w-prose text-pretty">
              FolioMind combines layout parsing, OCR, vector search, and AI reasoning to deliver context-grounded answers with clickable page citations.
            </p>
            <div className="flex flex-wrap items-center gap-gutter-md pt-gutter-sm">
              <button type="button" onClick={onGetStarted} className="inline-flex items-center justify-center gap-gutter-sm px-gutter-xl py-gutter-md rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors">
                <span className="font-label text-label-lg">Get Started</span>
                <ArrowRight size={18} />
              </button>
              <span className="font-mono text-mono-sm text-light-on-surface-variant">PDF • OCR • Tables • Diagrams</span>
            </div>
          </div>

          <div className="lg:col-span-5">
            <article className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl shadow-sm flex flex-col gap-gutter-md">
              <header className="flex items-center justify-between border-b border-light-outline-variant pb-gutter-sm">
                <span className="font-title text-title-md text-light-on-surface">Source-Verified Answer</span>
                <span className="px-gutter-sm py-gutter-xs rounded-sm bg-light-secondary-container text-light-on-secondary-container font-mono text-mono-sm tabular-nums">p. 14 • 0.94</span>
              </header>
              <p className="font-body text-body-md text-light-on-surface text-pretty">
                “Hybrid retrieval improves scanned table recall to 94.2% while reducing unsupported claims to 1.4%.”
              </p>
              <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-md flex items-center justify-between">
                <span className="font-mono text-mono-sm text-light-on-surface-variant">Vector search + AI RAG</span>
                <span className="font-label text-label-md text-light-tertiary">Verified</span>
              </div>
            </article>
          </div>
        </section>

        <section className="bg-light-surface-container-low border-t border-light-outline-variant py-section px-page-margin">
          <div className="max-w-6xl mx-auto flex flex-col gap-gutter-xl">
            <div className="flex flex-col gap-gutter-xs">
              <h2 className="font-headline text-headline-md text-light-on-surface">Built for multimodal accuracy</h2>
              <p className="font-body text-body-md text-light-on-surface-variant max-w-prose">
                Every uploaded file passes through structured extraction, vector indexing, and citation verification.
              </p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-lg items-stretch">
              <article className="h-full rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-sm">
                <h3 className="font-title text-title-lg text-light-on-surface">OCR, Table &amp; Chart Extraction</h3>
                <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                  Extract clean text streams alongside table rows and diagram captions from scanned pages and images.
                </p>
              </article>
              <article className="h-full rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-sm">
                <h3 className="font-title text-title-lg text-light-on-surface">Hybrid Vector Retrieval &amp; Grounding</h3>
                <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                  Rank relevant chunks with page-level provenance so every claim links back to its source.
                </p>
              </article>
            </div>
          </div>
        </section>
      </main>

      <footer className="bg-light-surface-container-lowest border-t border-light-outline-variant px-page-margin py-gutter-lg">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-gutter-md">
          <span className="font-body text-body-sm text-light-on-surface-variant">FolioMind — Multimodal RAG Document Intelligence</span>
          <span className="font-mono text-mono-sm text-light-on-surface-variant">FastAPI • Groq • ChromaDB</span>
        </div>
      </footer>
    </div>
  );
}