import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  FileText,
  Image as ImageIcon,
  Layers,
  Loader2,
  ScanText,
  Sparkles,
  Table2,
  X,
} from 'lucide-react';
import { api, fetchDocumentPreview } from '../api.js';
import { chunkMeta, fileKind, formatBytes } from '../utils.js';
import MarkdownContent from './MarkdownContent.jsx';

const VISUAL_ICONS = {
  chart: BarChart3,
  diagram: Layers,
  table: Table2,
  photo: ImageIcon,
  other: ImageIcon,
};

const PIPELINE_LABELS = [
  ['pymupdf', 'PyMuPDF'],
  ['pdfplumber', 'pdfplumber'],
  ['tesseract_ocr', 'Tesseract OCR'],
  ['docling', 'Docling'],
  ['gemini_vision', 'AI vision'],
];

export default function DocumentPreview({
  documentId,
  initialPage = 1,
  initialTab = 'extracted',
  onClose,
  onSummarize,
  onUseInChat,
  onAskQuestion,
  summarizing,
  inline = false,
}) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [page, setPage] = useState(initialPage || 1);
  const [tab, setTab] = useState(initialTab || 'extracted');
  const [previewUrl, setPreviewUrl] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [zoom, setZoom] = useState(100);
  const [layer, setLayer] = useState('visual');
  const [questions, setQuestions] = useState([]);
  const [insights, setInsights] = useState({ key_facts: [], key_dates: [], tags: [] });
  const scrollRef = useRef(null);
  const dragRef = useRef(null);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    setDetail(null);
    setPage(initialPage || 1);
    setTab(initialTab || 'extracted');
    api
      .getDocument(documentId)
      .then((data) => {
        if (cancelled) return;
        setDetail(data);
        const maxPage = Math.max(1, data.pages?.length || data.page_count || 1);
        setPage(Math.min(Math.max(1, initialPage || 1), maxPage));
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Could not load this document.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [documentId, initialPage, initialTab]);

  useEffect(() => {
    function onKeyDown(event) {
      if (event.key === 'Escape') onClose?.();
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  useEffect(() => {
    if (!detail || detail.status !== 'ready') {
      setQuestions([]);
      return undefined;
    }
    let cancelled = false;
    api
      .getDocumentQuestions(documentId)
      .then((data) => {
        if (!cancelled) setQuestions(Array.isArray(data?.questions) ? data.questions : []);
      })
      .catch(() => {
        if (!cancelled) setQuestions([]);
      });
    return () => {
      cancelled = true;
    };
  }, [detail?.id, detail?.status, documentId]);

  useEffect(() => {
    if (!detail || detail.status !== 'ready') {
      setInsights({ key_facts: [], key_dates: [], tags: [] });
      return undefined;
    }
    let cancelled = false;
    api
      .getDocumentInsights(documentId)
      .then((data) => {
        if (cancelled) return;
        setInsights({
          key_facts: Array.isArray(data?.key_facts) ? data.key_facts : [],
          key_dates: Array.isArray(data?.key_dates) ? data.key_dates : [],
          tags: Array.isArray(data?.tags) ? data.tags : [],
        });
      })
      .catch(() => {
        if (!cancelled) setInsights({ key_facts: [], key_dates: [], tags: [] });
      });
    return () => {
      cancelled = true;
    };
  }, [detail?.id, detail?.status, documentId]);

  useEffect(() => {
    if (!detail) return undefined;
    const pageData = detail.pages?.find((item) => item.page_number === page);
    if (!pageData?.has_preview) {
      setPreviewUrl(null);
      setPreviewError('No preview image exists for this page.');
      setPreviewLoading(false);
      return;
    }
    let cancelled = false;
    let objectUrl = null;
    setPreviewUrl(null);
    setPreviewError('');
    setPreviewLoading(true);
    fetchDocumentPreview(documentId, page)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setPreviewUrl(objectUrl);
      })
      .catch((err) => {
        if (cancelled) return;
        setPreviewUrl(null);
        setPreviewError(err.message || 'No preview image exists for this page.');
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [detail, documentId, page]);

  // Left-button drag pans the page area, like a hand tool in a PDF viewer.
  function handlePanStart(event) {
    if (event.button !== 0) return;
    const el = scrollRef.current;
    if (!el) return;
    dragRef.current = {
      startX: event.clientX,
      startY: event.clientY,
      scrollLeft: el.scrollLeft,
      scrollTop: el.scrollTop,
    };
    setDragging(true);
    event.preventDefault();
  }

  function handlePanMove(event) {
    const drag = dragRef.current;
    const el = scrollRef.current;
    if (!drag || !el) return;
    el.scrollLeft = drag.scrollLeft - (event.clientX - drag.startX);
    el.scrollTop = drag.scrollTop - (event.clientY - drag.startY);
  }

  function handlePanEnd() {
    if (!dragRef.current) return;
    dragRef.current = null;
    setDragging(false);
  }

  const currentPage = detail?.pages?.find((item) => item.page_number === page) || detail?.pages?.[0] || null;
  const totalPages = detail?.pages?.length || detail?.page_count || 0;
  const isImage = detail ? fileKind(detail.filename, detail.file_type) === 'image' : false;
  const showPageNav = totalPages > 1 && !isImage;
  const pipeline = detail?.metadata?.pipeline || {};
  const visualsMeta = detail?.metadata?.visuals || {};

  const tablesCount = currentPage?.tables?.length || 0;
  const visualsCount = currentPage?.images?.length || 0;

  function renderExtracted() {
    if (!currentPage) return null;
    const hasText = Boolean(currentPage.text?.trim());
    const hasOcr = Boolean(currentPage.ocr_text?.trim());
    if (!hasText && !hasOcr) {
      return (
        <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-sm items-center text-center">
          <ScanText size={26} className="text-light-on-surface-variant" />
          <strong className="font-title text-title-md text-light-on-surface">No text was extracted from this page</strong>
          <p className="font-body text-body-sm text-light-on-surface-variant">
            It may be a scan or a visual-only page. Check the Visuals tab, or install Tesseract OCR and re-upload.
          </p>
        </div>
      );
    }
    return (
      <div className="flex flex-col gap-gutter-md">
        {hasText && (
          <div className="flex flex-col gap-gutter-xs">
            <span className="font-label text-label-md text-light-on-surface-variant">Text layer</span>
            <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-md font-body text-body-md text-light-on-surface whitespace-pre-wrap">
              {currentPage.text}
            </div>
          </div>
        )}
        {hasOcr && (
          <div className="flex flex-col gap-gutter-xs">
            <span className="font-label text-label-md text-light-secondary flex items-center gap-gutter-xs">
              <ScanText size={13} /> OCR text (Tesseract)
            </span>
            <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-md font-mono text-mono-sm text-light-on-surface whitespace-pre-wrap">
              {currentPage.ocr_text}
            </div>
          </div>
        )}
      </div>
    );
  }

  function renderTables() {
    if (!currentPage?.tables?.length) {
      return (
        <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-sm items-center text-center">
          <Table2 size={26} className="text-light-on-surface-variant" />
          <strong className="font-title text-title-md text-light-on-surface">No tables detected on this page</strong>
          <p className="font-body text-body-sm text-light-on-surface-variant">Tables on other pages appear when you switch pages.</p>
        </div>
      );
    }
    return (
      <div className="flex flex-col gap-gutter-md">
        {currentPage.tables.map((table, index) => (
          <div key={index} className="rounded bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md">
            <div className="flex items-center gap-gutter-xs font-label text-label-md text-light-on-surface mb-gutter-sm">
              <Table2 size={14} /> Table {index + 1}
            </div>
            <MarkdownContent content={table.markdown || ''} />
          </div>
        ))}
      </div>
    );
  }

  function renderVisuals() {
    if (!currentPage?.images?.length) {
      return (
        <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-sm items-center text-center">
          <ImageIcon size={26} className="text-light-on-surface-variant" />
          <strong className="font-title text-title-md text-light-on-surface">No visuals found on this page</strong>
          <p className="font-body text-body-sm text-light-on-surface-variant">Embedded images, charts and diagrams appear here after they are detected.</p>
        </div>
      );
    }
    return (
      <div className="flex flex-col gap-gutter-md">
        {currentPage.images.map((visual, index) => {
          const vision = visual.vision || {};
          const Icon = VISUAL_ICONS[vision.kind] || ImageIcon;
          const meta = chunkMeta(vision.kind === 'photo' ? 'image' : vision.kind || 'image');
          return (
            <div key={index} className="rounded bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
              <div className="flex items-center justify-between gap-gutter-sm">
                <span className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-sm bg-light-secondary-container text-light-on-secondary-container font-mono text-mono-sm">
                  <Icon size={14} /> {meta.label}
                </span>
                <span className="font-mono text-mono-sm text-light-on-surface-variant">
                  {visual.source === 'page_render' ? 'Page render' : visual.source === 'upload' ? 'Uploaded image' : 'Embedded'} · {visual.width || '?'}×{visual.height || '?'}
                </span>
              </div>
              {vision.status === 'ok' ? (
                <>
                  <h4 className="font-title text-title-md text-light-on-surface">{vision.title || `Visual ${index + 1}`}</h4>
                  <p className="font-body text-body-md text-light-on-surface">{vision.description}</p>
                  {vision.insights?.length > 0 && (
                    <ul className="list-disc pl-gutter-lg font-body text-body-sm text-light-on-surface-variant">
                      {vision.insights.map((insight, i) => (
                        <li key={i}>{insight}</li>
                      ))}
                    </ul>
                  )}
                  {vision.extracted_text && (
                    <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-md">
                      <span className="font-label text-label-sm text-light-on-surface-variant">Visible text</span>
                      <p className="font-body text-body-sm text-light-on-surface">{vision.extracted_text}</p>
                    </div>
                  )}
                </>
              ) : (
                <div className="flex items-start gap-gutter-sm text-light-error">
                  <AlertCircle size={15} className="mt-0.5" />
                  <span className="font-body text-body-sm">
                    {vision.error || 'This visual was not analysed. Add the AI API key to the backend .env and upload again.'}
                  </span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  }

  const content = (
    <div className={inline ? 'h-full flex flex-col bg-light-surface-container-lowest rounded-md overflow-hidden' : 'fixed inset-0 z-50 flex items-center justify-center bg-light-scrim/45 p-gutter-lg'}>
      <div className={inline ? 'h-full flex flex-col' : 'w-full max-w-4xl rounded-md bg-light-surface-container-lowest border border-light-outline-variant shadow-lg flex flex-col max-h-[90vh]'}>
        <header className="flex items-center justify-between gap-gutter-md px-gutter-lg py-gutter-md border-b border-light-outline-variant">
          <div className="flex items-center gap-gutter-sm min-w-0">
            <span className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-primary text-light-on-primary">
              {detail && fileKind(detail.filename, detail.file_type) === 'image' ? <ImageIcon size={17} /> : <FileText size={17} />}
            </span>
            <div className="min-w-0">
              <h2 className="font-title text-title-md text-light-on-surface truncate" title={detail?.filename}>{detail?.filename || 'Loading document…'}</h2>
              {detail && (
                <p className="font-body text-body-sm text-light-on-surface-variant">
                  {detail.status === 'ready'
                    ? `${detail.page_count} page${detail.page_count === 1 ? '' : 's'} · ${detail.chunk_count} chunks · ${formatBytes(detail.size_bytes)}`
                    : detail.status === 'failed'
                      ? `Processing failed · ${formatBytes(detail.size_bytes)}`
                      : `Processing · ${formatBytes(detail.size_bytes)}`}
                </p>
              )}
            </div>
          </div>
          <div className="flex items-center gap-gutter-sm">
            {detail && (
              <>
                <button
                  type="button"
                  onClick={() => onUseInChat?.(detail)}
                  disabled={detail.status !== 'ready'}
                  className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface-container-low text-light-on-surface hover:bg-light-surface-container disabled:opacity-40 font-label text-label-md"
                  title="Limit the chat scope to this document"
                >
                  <Layers size={15} /> Use in chat
                </button>
                <button
                  type="button"
                  onClick={() => onSummarize?.(detail)}
                  disabled={detail.status !== 'ready' || summarizing}
                  className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container disabled:opacity-40 font-label text-label-md"
                >
                  {summarizing ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
                  {summarizing ? 'Summarizing…' : 'Summarize'}
                </button>
              </>
            )}
            <button type="button" onClick={onClose} aria-label="Close preview" className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface hover:bg-light-surface-container">
              <X size={20} />
            </button>
          </div>
        </header>

        {loading ? (
          <div className="flex-1 flex items-center justify-center gap-gutter-sm text-light-on-surface-variant">
            <Loader2 size={26} className="animate-spin" />
            <span>Opening document…</span>
          </div>
        ) : error ? (
          <div className="flex-1 flex flex-col items-center justify-center gap-gutter-sm text-light-error">
            <AlertCircle size={26} />
            <strong className="font-title text-title-md">Could not open this document</strong>
            <span className="font-body text-body-sm">{error}</span>
          </div>
        ) : (
          <div className="flex-1 grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] min-h-0">
            <section className="flex flex-col bg-light-surface-container p-gutter-lg gap-gutter-lg min-h-0 overflow-auto">
              <div className="flex flex-wrap items-center justify-between gap-gutter-md rounded-md bg-light-surface-container-lowest border border-light-outline-variant px-gutter-lg py-gutter-sm">
                <div className="flex items-center gap-gutter-sm min-w-0">
                  <span className="material-symbols-outlined text-title-lg text-light-primary" aria-hidden="true">picture_as_pdf</span>
                  <span className="font-title text-title-md text-light-on-surface truncate">{detail?.filename}</span>
                </div>
                <div className="flex flex-wrap items-center gap-gutter-md">
                  <div className="flex items-center gap-gutter-xs">
                    <button type="button" onClick={() => setPage((v) => Math.max(1, v - 1))} disabled={page <= 1 || !showPageNav} aria-label="Previous page" className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container disabled:opacity-40">
                      <ChevronLeft size={17} />
                    </button>
                    <span className="font-mono text-mono-sm text-light-on-surface px-gutter-sm tabular-nums">Page {page} of {totalPages || 1}</span>
                    <button type="button" onClick={() => setPage((v) => Math.min(totalPages, v + 1))} disabled={page >= totalPages || !showPageNav} aria-label="Next page" className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container disabled:opacity-40">
                      <ChevronRight size={17} />
                    </button>
                  </div>
                  <div className="flex items-center gap-gutter-xs border-l border-light-outline-variant pl-gutter-md">
                    <button type="button" onClick={() => setZoom((v) => Math.max(70, v - 10))} aria-label="Zoom out" className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container">
                      <span className="material-symbols-outlined text-title-md" aria-hidden="true">remove</span>
                    </button>
                    <span className="font-mono text-mono-sm text-light-on-surface px-gutter-xs tabular-nums">{zoom}%</span>
                    <button type="button" onClick={() => setZoom((v) => Math.min(150, v + 10))} aria-label="Zoom in" className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container">
                      <span className="material-symbols-outlined text-title-md" aria-hidden="true">add</span>
                    </button>
                  </div>
                  <div className="flex items-center gap-gutter-xs bg-light-surface-container-low p-gutter-xs rounded border border-light-outline-variant">
                    <button type="button" onClick={() => setLayer('visual')} className={`px-gutter-sm py-gutter-xs rounded-sm font-label text-label-md ${layer === 'visual' ? 'bg-light-surface-container-lowest text-light-primary' : 'text-light-on-surface-variant'}`}>Page</button>
                    <button type="button" onClick={() => setLayer('ocr')} className={`px-gutter-sm py-gutter-xs rounded-sm font-label text-label-md ${layer === 'ocr' ? 'bg-light-surface-container-lowest text-light-primary' : 'text-light-on-surface-variant'}`}>OCR Text</button>
                  </div>
                </div>
              </div>

              <div
                ref={scrollRef}
                className={`flex-1 overflow-auto ${dragging ? 'cursor-grabbing select-none' : 'cursor-grab'}`}
                onMouseDown={handlePanStart}
                onMouseMove={handlePanMove}
                onMouseUp={handlePanEnd}
                onMouseLeave={handlePanEnd}
                onDragStart={(event) => event.preventDefault()}
              >
                <div
                  className="mx-auto rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-section shadow-sm"
                  style={{
                    width: `${zoom}%`,
                    maxWidth: `calc(42rem * ${zoom / 100})`,
                    fontSize: `${zoom}%`,
                  }}
                >
                  {layer === 'visual' ? (
                    <div className="flex flex-col gap-gutter-lg">
                      <header className="flex items-baseline justify-between border-b border-light-outline-variant pb-gutter-md">
                        <span className="font-mono text-mono-sm text-light-on-surface-variant">Page {page} of {totalPages || 1}</span>
                        <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">{page}</span>
                      </header>
                      {previewLoading ? (
                        <div className="flex items-center justify-center gap-gutter-sm py-gutter-xl text-light-on-surface-variant">
                          <Loader2 size={24} className="animate-spin" />
                          <span>Rendering page…</span>
                        </div>
                      ) : previewUrl ? (
                        <img src={previewUrl} alt={`${detail?.filename} – page ${page}`} className="w-full rounded" />
                      ) : (
                        <div className="flex flex-col items-center justify-center gap-gutter-sm py-gutter-xl text-light-on-surface-variant">
                          <FileText size={28} />
                          <strong className="font-title text-title-md text-light-on-surface">No page preview available</strong>
                          <span className="font-body text-body-sm">{previewError || 'Use the extracted content panel to read this document.'}</span>
                        </div>
                      )}
                    </div>
                  ) : (
                    <pre className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-lg font-mono text-mono-sm text-light-on-surface whitespace-pre-wrap leading-relaxed">
                      {currentPage?.ocr_text || currentPage?.text || 'No extracted text for this page.'}
                    </pre>
                  )}
                </div>
              </div>
            </section>

            <section className="flex flex-col bg-light-surface-container-lowest border-l border-light-outline-variant p-gutter-lg gap-gutter-md min-h-0 overflow-auto">
              {detail?.error && (
                <div className="rounded bg-light-error-container border border-light-error-container p-gutter-md flex items-start gap-gutter-sm">
                  <AlertCircle size={16} className="text-light-on-error-container mt-0.5" />
                  <span className="font-body text-body-sm text-light-on-error-container">{detail.error}</span>
                </div>
              )}

              <div className="flex flex-wrap gap-gutter-xs">
                {PIPELINE_LABELS.map(([key, label]) => (
                  <span key={key} className={`px-gutter-xs py-0.5 rounded-sm font-mono text-mono-sm ${pipeline[key] ? 'bg-light-tertiary-container text-light-on-tertiary-container' : 'bg-light-surface-container-low text-light-on-surface-variant'}`} title={pipeline[key] ? `${label} was used` : `${label} was not used`}>
                    {label}
                  </span>
                ))}
                {detail?.metadata?.visuals?.total > 0 && (
                  <span className="font-mono text-mono-sm text-light-on-surface-variant">
                    {visualsMeta.analysed || 0}/{visualsMeta.total} visuals analysed
                    {visualsMeta.unavailable > 0 ? ' · AI key missing during upload' : ''}
                  </span>
                )}
              </div>

              {insights.tags.length > 0 && (
                <div className="flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface-variant">Tags</span>
                  <div className="flex flex-wrap gap-gutter-xs">
                    {insights.tags.map((tag, index) => (
                      <span key={index} className="px-gutter-sm py-0.5 rounded-full bg-light-secondary-container text-light-on-secondary-container font-label text-label-md">
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {insights.key_facts.length > 0 && (
                <div className="flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface-variant">Key facts</span>
                  <ul className="list-disc pl-gutter-lg flex flex-col gap-gutter-xs font-body text-body-sm text-light-on-surface">
                    {insights.key_facts.map((fact, index) => (
                      <li key={index}>{fact}</li>
                    ))}
                  </ul>
                </div>
              )}

              {insights.key_dates.length > 0 && (
                <div className="flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface-variant">Key dates</span>
                  <ul className="flex flex-col gap-gutter-xs">
                    {insights.key_dates.map((item, index) => (
                      <li key={index} className="flex flex-col rounded border border-light-outline-variant bg-light-surface-container-low px-gutter-sm py-gutter-xs">
                        <strong className="font-label text-label-md text-light-primary">{item.date}</strong>
                        {item.context && (
                          <span className="font-body text-body-sm text-light-on-surface-variant">{item.context}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {questions.length > 0 && (
                <div className="flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-light-on-surface-variant">Suggested questions</span>
                  <div className="flex flex-col gap-gutter-xs">
                    {questions.map((question, index) => (
                      <button
                        type="button"
                        key={index}
                        onClick={() => onAskQuestion?.(question)}
                        className="text-left rounded border border-light-outline-variant bg-light-surface-container-low hover:border-light-secondary px-gutter-sm py-gutter-xs font-body text-body-sm text-light-on-surface"
                      >
                        {question}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex items-center gap-gutter-xs bg-light-surface-container-low p-gutter-xs rounded border border-light-outline-variant">
                <button type="button" onClick={() => setTab('extracted')} className={`px-gutter-sm py-gutter-xs rounded-sm font-label text-label-md ${tab === 'extracted' ? 'bg-light-surface-container-lowest text-light-primary' : 'text-light-on-surface-variant'}`}>
                  <FileText size={15} className="inline mr-gutter-xs" /> Extracted
                </button>
                <button type="button" onClick={() => setTab('tables')} className={`px-gutter-sm py-gutter-xs rounded-sm font-label text-label-md ${tab === 'tables' ? 'bg-light-surface-container-lowest text-light-primary' : 'text-light-on-surface-variant'}`}>
                  <Table2 size={15} className="inline mr-gutter-xs" /> Tables <span className="ml-gutter-xs">{tablesCount}</span>
                </button>
                <button type="button" onClick={() => setTab('visuals')} className={`px-gutter-sm py-gutter-xs rounded-sm font-label text-label-md ${tab === 'visuals' ? 'bg-light-surface-container-lowest text-light-primary' : 'text-light-on-surface-variant'}`}>
                  <ImageIcon size={15} className="inline mr-gutter-xs" /> Visuals <span className="ml-gutter-xs">{visualsCount}</span>
                </button>
              </div>

              <div className="flex-1 overflow-auto">
                {!currentPage ? (
                  <div className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-sm items-center text-center">
                    <AlertCircle size={26} className="text-light-on-surface-variant" />
                    <strong className="font-title text-title-md text-light-on-surface">No extracted pages</strong>
                    <p className="font-body text-body-sm text-light-on-surface-variant">This document has no stored page content.</p>
                  </div>
                ) : tab === 'extracted' ? (
                  renderExtracted()
                ) : tab === 'tables' ? (
                  renderTables()
                ) : (
                  renderVisuals()
                )}
              </div>
            </section>
          </div>
        )}
      </div>
    </div>
  );

  if (inline) return content;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-light-scrim/45 p-gutter-lg" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose?.(); }}>
      {content}
    </div>
  );
}