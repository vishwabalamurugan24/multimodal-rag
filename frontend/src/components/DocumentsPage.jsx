import { useMemo, useState } from 'react';
import { api } from '../api.js';
import { fileKind, formatBytes, truncate } from '../utils.js';

function formatBadge(doc) {
  const kind = fileKind(doc.filename, doc.file_type);
  if (kind === 'image') return { label: 'IMG', cls: 'bg-light-secondary-container text-light-on-secondary-container' };
  if (doc.filename?.toLowerCase().endsWith('.txt') || doc.filename?.toLowerCase().endsWith('.md')) {
    return { label: 'TXT', cls: 'bg-light-surface-container-high text-light-on-surface' };
  }
  return { label: 'PDF', cls: 'bg-light-primary-container text-light-on-primary' };
}

function statusBadge(doc) {
  if (doc.status === 'ready') return { label: 'Indexed', cls: 'bg-light-tertiary-container text-light-on-tertiary-container' };
  if (doc.status === 'processing') return { label: 'Processing', cls: 'bg-light-secondary-container text-light-on-secondary-container' };
  return { label: 'Failed', cls: 'bg-light-error-container text-light-on-error-container' };
}

export default function DocumentsPage({ documents, onOpenUpload, onPreviewDocument, onOpenCitation, onDeleteDocument, onSummarizeDocument, summarizingId }) {
  const [query, setQuery] = useState('');
  const [format, setFormat] = useState('all');
  const [searchText, setSearchText] = useState('');
  const [searching, setSearching] = useState(false);
  const [searchResults, setSearchResults] = useState(null);
  const [searchError, setSearchError] = useState('');

  async function runSearch() {
    const text = searchText.trim();
    if (!text || searching) return;
    setSearching(true);
    setSearchError('');
    try {
      const data = await api.search(text, 8);
      setSearchResults(Array.isArray(data?.results) ? data.results : []);
    } catch (error) {
      setSearchError(error.message || 'Search failed.');
      setSearchResults([]);
    } finally {
      setSearching(false);
    }
  }

  const filtered = useMemo(() => {
    return documents.filter((doc) => {
      const fb = formatBadge(doc).label;
      const matchesFormat = format === 'all' || fb === format;
      const matchesQuery = !query.trim() || doc.filename.toLowerCase().includes(query.trim().toLowerCase());
      return matchesFormat && matchesQuery;
    });
  }, [documents, query, format]);

  const totalPages = documents.reduce((sum, d) => sum + (d.page_count || 0), 0);
  const totalBytes = documents.reduce((sum, d) => sum + (d.size_bytes || 0), 0);

  return (
    <main className="flex-1 w-full max-w-7xl mx-auto px-page-margin py-section flex flex-col gap-gutter-xl">
      <section className="flex flex-col md:flex-row md:items-end justify-between gap-gutter-lg">
        <div className="flex flex-col gap-gutter-xs">
          <h1 className="font-headline text-headline-lg-mobile md:text-headline-lg text-light-on-surface">My Documents</h1>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-prose">
            Manage uploaded PDFs, scanned images, tables, and OCR status indexed in your vector store.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-gutter-md">
          <div className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant px-gutter-lg py-gutter-sm flex items-center gap-gutter-sm">
            <span className="font-mono text-mono-sm text-light-on-surface-variant">Total Files</span>
            <span className="font-headline text-title-lg text-light-on-surface tabular-nums">{documents.length}</span>
          </div>
          <div className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant px-gutter-lg py-gutter-sm flex items-center gap-gutter-sm">
            <span className="font-mono text-mono-sm text-light-on-surface-variant">Indexed Pages</span>
            <span className="font-headline text-title-lg text-light-tertiary tabular-nums">{totalPages}</span>
          </div>
          <div className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant px-gutter-lg py-gutter-sm flex items-center gap-gutter-sm">
            <span className="font-mono text-mono-sm text-light-on-surface-variant">Storage Used</span>
            <span className="font-headline text-title-lg text-light-on-surface tabular-nums">{formatBytes(totalBytes)}</span>
          </div>
        </div>
      </section>

      <section aria-label="Document filters" className="flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-md rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md">
        <div className="flex flex-wrap items-center gap-gutter-md flex-1">
          <label className="flex flex-col w-full sm:max-w-xs">
            <span className="sr-only">Search documents</span>
            <div className="relative flex items-center">
              <span className="material-symbols-outlined absolute left-3 text-title-lg text-light-on-surface-variant pointer-events-none" aria-hidden="true">search</span>
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search by filename or status..."
                className="w-full rounded bg-light-surface-container-low border border-light-outline-variant pl-10 pr-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
              />
            </div>
          </label>

          <div className="flex flex-wrap items-center gap-gutter-xs" role="group" aria-label="Filter by format">
            {['all', 'PDF', 'IMG', 'TXT'].map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFormat(f)}
                className={`px-gutter-md py-gutter-xs rounded-full font-label text-label-md ${
                  format === f
                    ? 'bg-light-primary text-light-on-primary'
                    : 'bg-light-surface-container-low text-light-on-surface-variant border border-light-outline-variant hover:text-light-on-surface'
                }`}
              >
                {f === 'all' ? 'All' : f === 'IMG' ? 'Images' : f}
              </button>
            ))}
          </div>
        </div>
        <button
          type="button"
          onClick={onOpenUpload}
          className="shrink-0 inline-flex items-center justify-center gap-gutter-sm px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container"
        >
          <span className="material-symbols-outlined text-title-lg" aria-hidden="true">upload_file</span>
          <span className="font-label text-label-lg">Upload</span>
        </button>
      </section>

      <section aria-label="Search inside documents" className="flex flex-col gap-gutter-md rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md">
        <form
          className="flex flex-col sm:flex-row gap-gutter-sm"
          onSubmit={(event) => {
            event.preventDefault();
            runSearch();
          }}
        >
          <label className="flex-1">
            <span className="sr-only">Search inside documents</span>
            <input
              type="text"
              value={searchText}
              onChange={(event) => setSearchText(event.target.value)}
              placeholder="Search inside all documents, e.g. “total revenue in 2024”"
              className="w-full rounded bg-light-surface-container-low border border-light-outline-variant px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
            />
          </label>
          <button
            type="submit"
            disabled={searching || !searchText.trim()}
            className="shrink-0 inline-flex items-center justify-center gap-gutter-sm px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container disabled:opacity-50"
          >
            <span className="material-symbols-outlined text-title-lg" aria-hidden="true">manage_search</span>
            <span className="font-label text-label-lg">{searching ? 'Searching…' : 'AI search'}</span>
          </button>
        </form>

        {searchError && <p className="font-body text-body-sm text-light-error">{searchError}</p>}

        {searchResults && (
          <div className="flex flex-col gap-gutter-sm">
            <div className="flex items-center justify-between gap-gutter-sm">
              <span className="font-label text-label-md text-light-on-surface-variant">
                {searchResults.length} result{searchResults.length === 1 ? '' : 's'} for “{truncate(searchText.trim(), 48)}”
              </span>
              <button
                type="button"
                onClick={() => setSearchResults(null)}
                className="font-label text-label-md text-light-secondary"
              >
                Clear
              </button>
            </div>
            {searchResults.length === 0 ? (
              <p className="font-body text-body-sm text-light-on-surface-variant">No matching pages found. Try other words, or upload the missing document.</p>
            ) : (
              <div className="flex flex-col gap-gutter-xs">
                {searchResults.map((result, index) => (
                  <button
                    type="button"
                    key={`${result.document_id}-${result.page_number}-${index}`}
                    onClick={() => onOpenCitation?.(result)}
                    className="text-left rounded border border-light-outline-variant bg-light-surface-container-low hover:border-light-primary p-gutter-sm flex flex-col gap-gutter-xs"
                  >
                    <span className="flex items-center justify-between gap-gutter-sm">
                      <strong className="font-title text-title-sm text-light-on-surface truncate">{result.filename}</strong>
                      <span className="shrink-0 font-mono text-mono-sm text-light-on-surface-variant">
                        {result.page_number ? `Page ${result.page_number}` : 'Document-wide'} · {result.chunk_type}
                      </span>
                    </span>
                    <span className="font-body text-body-sm text-light-on-surface-variant">{result.snippet}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {filtered.length === 0 ? (
        <div className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-section flex flex-col items-center justify-center text-center gap-gutter-md">
          <span className="material-symbols-outlined text-headline-lg text-light-on-surface-variant" aria-hidden="true">folder_open</span>
          <h2 className="font-headline text-headline-sm text-light-on-surface">No matching documents</h2>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-md">
            Try clearing your search filter or upload a new PDF, scanned document, or chart.
          </p>
        </div>
      ) : (
        <section aria-label="Documents grid" className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-gutter-lg items-stretch">
          {filtered.map((doc) => {
            const fb = formatBadge(doc);
            const sb = statusBadge(doc);
            return (
              <article key={doc.id} className="h-full rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-lg flex flex-col justify-between gap-gutter-md">
                <div className="flex flex-col gap-gutter-md">
                  <header className="flex items-start justify-between gap-gutter-sm">
                    <span className={`inline-flex items-center px-gutter-sm py-gutter-xs rounded-sm font-mono text-mono-sm ${fb.cls}`}>{fb.label}</span>
                    <span className={`inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full font-label ${sb.cls}`}>
                      <span className="text-label-md">{sb.label}</span>
                    </span>
                  </header>
                  <div className="flex flex-col gap-gutter-xs">
                    <h2 className="font-title text-title-lg text-light-on-surface">{truncate(doc.filename, 40)}</h2>
                    <p className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                      {doc.page_count || 0} pages • {formatBytes(doc.size_bytes)} • {doc.status}
                    </p>
                    <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                      {doc.error || 'Indexed and ready for retrieval.'}
                    </p>
                    {Array.isArray(doc.metadata?.insights?.tags) && doc.metadata.insights.tags.length > 0 && (
                      <div className="flex flex-wrap gap-gutter-xs">
                        {doc.metadata.insights.tags.map((tag, index) => (
                          <span
                            key={index}
                            className="px-gutter-sm py-0.5 rounded-full bg-light-secondary-container text-light-on-secondary-container font-label text-label-md"
                          >
                            {tag}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
                <footer className="flex items-center justify-between gap-gutter-sm pt-gutter-md border-t border-light-outline-variant">
                  <button
                    type="button"
                    onClick={() => onPreviewDocument?.(doc, 1)}
                    className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded text-light-primary hover:bg-light-surface-container-low font-label text-label-md transition-colors"
                  >
                    Open in workspace
                    <span className="material-symbols-outlined text-title-sm" aria-hidden="true">arrow_forward</span>
                  </button>
                  <div className="flex items-center gap-gutter-xs">
                    {doc.status === 'ready' && (
                      <button
                        type="button"
                        onClick={() => onSummarizeDocument?.(doc)}
                        disabled={summarizingId === doc.id}
                        className="inline-flex items-center justify-center w-8 h-8 rounded text-light-on-surface-variant hover:text-light-primary hover:bg-light-surface-container-low transition-colors disabled:opacity-40"
                        aria-label={`Summarize ${doc.filename}`}
                      >
                        <span className="material-symbols-outlined text-title-md" aria-hidden="true">
                          {summarizingId === doc.id ? 'progress_activity' : 'auto_awesome'}
                        </span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => onDeleteDocument?.(doc)}
                      className="inline-flex items-center justify-center w-8 h-8 rounded text-light-on-surface-variant hover:text-light-error hover:bg-light-error-container transition-colors"
                      aria-label={`Delete ${doc.filename}`}
                    >
                      <span className="material-symbols-outlined text-title-md" aria-hidden="true">delete</span>
                    </button>
                  </div>
                </footer>
              </article>
            );
          })}
        </section>
      )}
    </main>
  );
}