import { useEffect, useRef, useState } from 'react';
import { Loader2, Upload, X, CheckCircle2, AlertCircle, FileText, Eye } from 'lucide-react';
import { api, uploadDocument } from '../api.js';

const sleep = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

async function waitForDocument(documentId) {
  const deadline = Date.now() + 10 * 60 * 1000;
  while (Date.now() < deadline) {
    await sleep(2000);
    try {
      const doc = await api.getDocument(documentId);
      if (doc.status === 'ready' || doc.status === 'failed') return doc;
    } catch {
      /* Retry on a small network error until the deadline. */
    }
  }
  throw new Error('Processing is taking too long. Check My Documents for the status.');
}
import { formatBytes, truncate } from '../utils.js';

const FALLBACK_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif', '.txt', '.md', '.markdown'];

function newId() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function ItemIcon({ status }) {
  if (status === 'uploading') return <Loader2 size={17} className="animate-spin" />;
  if (status === 'ready') return <CheckCircle2 size={17} />;
  if (status === 'failed' || status === 'rejected') return <AlertCircle size={17} />;
  return <FileText size={17} />;
}

export default function UploadModal({ open, onClose, onUploaded, onPreview, status }) {
  const [items, setItems] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const itemsRef = useRef(items);
  const inputRef = useRef(null);

  const accepted = status?.supported_extensions?.length ? status.supported_extensions : FALLBACK_EXTENSIONS;
  const maxMb = status?.max_upload_mb || 25;

  useEffect(() => {
    itemsRef.current = items;
  }, [items]);

  useEffect(() => {
    if (open) {
      setItems([]);
      setDragOver(false);
      setUploading(false);
    }
  }, [open]);

  if (!open) return null;

  function updateItem(id, patch) {
    setItems((previous) => previous.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  }

  function addFiles(fileList) {
    const incoming = Array.from(fileList || []);
    if (!incoming.length) return;
    setItems((previous) => [
      ...previous,
      ...incoming.map((file) => {
        const ext = `.${(file.name.split('.').pop() || '').toLowerCase()}`;
        let error = '';
        if (!accepted.includes(ext)) error = `Unsupported file type (${ext}). Allowed: ${accepted.join(', ')}`;
        else if (file.size === 0) error = 'This file is empty.';
        else if (file.size > maxMb * 1024 * 1024) error = `File is larger than ${maxMb} MB.`;
        return {
          id: newId(),
          file,
          name: file.name,
          size: file.size,
          status: error ? 'rejected' : 'pending',
          progress: 0,
          error,
          doc: null,
        };
      }),
    ]);
  }

  function removeItem(id) {
    setItems((previous) => previous.filter((item) => item.id !== id));
  }

  function handleDrop(event) {
    event.preventDefault();
    event.stopPropagation();
    setDragOver(false);
    if (uploading) return;
    addFiles(event.dataTransfer.files);
  }

  function handleInput(event) {
    addFiles(event.target.files);
    event.target.value = '';
  }

  async function processAll() {
    const pending = itemsRef.current.filter((item) => item.status === 'pending');
    if (!pending.length) return;
    setUploading(true);
    for (const item of pending) {
      updateItem(item.id, { status: 'uploading', progress: 0, error: '' });
      try {
        let doc = await uploadDocument(item.file, {
          onProgress: (progress) => updateItem(item.id, { progress }),
        });
        if (doc.status === 'processing') {
          updateItem(item.id, { progress: 100, doc });
          doc = await waitForDocument(doc.id);
        }
        if (doc.status === 'ready') {
          updateItem(item.id, { status: 'ready', progress: 100, doc });
        } else {
          updateItem(item.id, {
            status: 'failed',
            progress: 100,
            doc,
            error: doc.error || 'The document could not be processed.',
          });
        }
        onUploaded?.(doc);
      } catch (error) {
        updateItem(item.id, {
          status: 'failed',
          progress: 100,
          error: error.message || 'Upload failed.',
        });
      }
    }
    setUploading(false);
  }

  function tryClose() {
    if (!uploading) onClose?.();
  }

  const pendingCount = items.filter((item) => item.status === 'pending').length;
  const readyCount = items.filter((item) => item.status === 'ready').length;
  const failedCount = items.filter((item) => item.status === 'failed' || item.status === 'rejected').length;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-light-scrim/45 p-gutter-lg"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) tryClose();
      }}
    >
      <section className="w-full max-w-xl rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl shadow-lg flex flex-col gap-gutter-lg">
        <header className="flex items-start justify-between gap-gutter-md">
          <div className="flex flex-col gap-gutter-xs">
            <h1 className="font-headline text-headline-sm text-light-on-surface">Upload documents</h1>
            <p className="font-body text-body-md text-light-on-surface-variant">
              Add PDFs, scanned documents, tables, or charts to your RAG knowledge base.
            </p>
          </div>
          <button
            type="button"
            onClick={tryClose}
            disabled={uploading}
            aria-label="Close upload dialog"
            className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface hover:bg-light-surface-container disabled:opacity-40"
          >
            <X size={18} />
          </button>
        </header>

        <div
          className={`rounded-md border-2 border-dashed p-section flex flex-col items-center justify-center text-center gap-gutter-sm cursor-pointer transition-colors ${
            dragOver ? 'border-light-secondary bg-light-surface-container' : 'border-light-outline-variant bg-light-surface-container-low hover:border-light-secondary'
          } ${uploading ? 'opacity-60 pointer-events-none' : ''}`}
          onDragEnter={(event) => {
            event.preventDefault();
            if (!uploading) setDragOver(true);
          }}
          onDragOver={(event) => {
            event.preventDefault();
            if (!uploading) setDragOver(true);
          }}
          onDragLeave={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) setDragOver(false);
          }}
          onDrop={handleDrop}
          onClick={() => !uploading && inputRef.current?.click()}
          role="button"
          tabIndex={0}
        >
          <span className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-light-surface-container-lowest border border-light-outline-variant text-light-primary">
            <Upload size={24} />
          </span>
          <p className="font-title text-title-md text-light-on-surface">Drag and drop files here, or browse</p>
          <p className="font-body text-body-sm text-light-on-surface-variant">
            PDF, PNG, JPG, TXT • Up to {maxMb} MB per file
          </p>
          <input
            ref={inputRef}
            type="file"
            multiple
            hidden
            accept={accepted.join(',')}
            onChange={handleInput}
          />
        </div>

        {items.length > 0 && (
          <div className="flex flex-col gap-gutter-sm">
            <div className="flex items-center justify-between">
              <span className="font-label text-label-md text-light-on-surface">Processing queue</span>
              <span className="font-mono text-mono-sm text-light-on-surface-variant">POST /documents/upload</span>
            </div>

            {items.map((item) => (
              <div key={item.id} className="rounded bg-light-surface-container-low border border-light-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
                <div className="flex items-center justify-between gap-gutter-sm">
                  <div className="flex items-center gap-gutter-sm min-w-0">
                    <span className="px-gutter-xs py-0.5 rounded-sm bg-light-primary-container text-light-on-primary font-mono text-mono-sm">
                      {item.name.split('.').pop()?.toUpperCase().slice(0, 3) || 'FILE'}
                    </span>
                    <span className="font-title text-title-sm text-light-on-surface truncate">{truncate(item.name, 40)}</span>
                  </div>
                  <span className="font-mono text-mono-sm text-light-secondary tabular-nums shrink-0">
                    {item.status === 'uploading' ? `${item.progress}%` : item.status === 'ready' ? '100%' : ''}
                  </span>
                </div>

                {item.status === 'uploading' && (
                  <div className="w-full h-2 rounded-full bg-light-surface-container-high overflow-hidden">
                    <div className="h-full bg-light-secondary transition-all" style={{ width: `${Math.max(6, item.progress)}%` }} />
                  </div>
                )}
                {item.status === 'ready' && (
                  <div className="w-full h-2 rounded-full bg-light-surface-container-high overflow-hidden">
                    <div className="h-full bg-light-tertiary w-full" />
                  </div>
                )}
                {item.status === 'failed' && (
                  <div className="w-full h-2 rounded-full bg-light-surface-container-high overflow-hidden">
                    <div className="h-full bg-light-error w-full" />
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                  <span className={`font-body text-body-sm ${item.status === 'failed' || item.status === 'rejected' ? 'text-light-error' : 'text-light-on-surface-variant'}`}>
                    {item.status === 'uploading'
                      ? (item.progress < 100 ? 'Uploading…' : 'Upload complete · reading pages…')
                      : item.status === 'pending'
                        ? 'Ready to upload and index.'
                        : item.status === 'ready'
                          ? `Indexed · ${item.doc.page_count} page${item.doc.page_count === 1 ? '' : 's'} · ${item.doc.chunk_count} chunks`
                          : item.error}
                  </span>
                  <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">{formatBytes(item.size)}</span>
                </div>

                {item.status === 'ready' && item.doc && (
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={() => onPreview?.(item.doc)}
                      className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface hover:bg-light-surface-container-low font-label text-label-md"
                    >
                      <Eye size={14} /> View
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {!status?.llm_configured && (
          <div className="rounded bg-light-error-container border border-light-error-container p-gutter-md flex items-start gap-gutter-sm">
            <AlertCircle size={16} className="text-light-on-error-container mt-0.5" />
            <span className="font-body text-body-sm text-light-on-error-container">
              AI is not configured, so images and charts will not be analysed.
            </span>
          </div>
        )}

        <footer className="flex items-center justify-end gap-gutter-sm pt-gutter-sm border-t border-light-outline-variant">
          <button
            type="button"
            onClick={tryClose}
            disabled={uploading}
            className="px-gutter-lg py-gutter-sm rounded border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface hover:bg-light-surface-container-low font-label text-label-lg disabled:opacity-40"
          >
            {readyCount > 0 || failedCount > 0 ? 'Close' : 'Cancel'}
          </button>
          {pendingCount > 0 && (
            <button
              type="button"
              onClick={processAll}
              disabled={uploading}
              className="px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container font-label text-label-lg disabled:opacity-60 inline-flex items-center gap-gutter-sm"
            >
              {uploading && <Loader2 size={16} className="animate-spin" />}
              {uploading ? 'Processing…' : `Process ${pendingCount} file${pendingCount === 1 ? '' : 's'}`}
            </button>
          )}
        </footer>
      </section>
    </div>
  );
}