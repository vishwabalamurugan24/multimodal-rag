import { useEffect, useState } from 'react';
import { truncate } from '../utils.js';

function DocIcon({ doc }) {
  const kind = doc.file_type?.startsWith('image/') ? 'image' : doc.filename?.toLowerCase().endsWith('.txt') ? 'txt' : 'pdf';
  const label = kind === 'image' ? 'IMG' : kind === 'txt' ? 'TXT' : 'PDF';
  const badgeClass =
    kind === 'image'
      ? 'bg-light-secondary-container text-light-on-secondary-container'
      : kind === 'txt'
        ? 'bg-light-surface-container-high text-light-on-surface'
        : 'bg-light-primary-container text-light-on-primary';
  return (
    <span className={`inline-flex items-center gap-gutter-xs px-gutter-xs py-gutter-xs rounded-sm font-mono text-mono-sm ${badgeClass}`}>
      {label}
    </span>
  );
}

function DocStatus({ doc }) {
  if (doc.status === 'processing') {
    return (
      <span className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-tertiary">
        <span className="w-2 h-2 rounded-full bg-light-tertiary animate-pulse" aria-hidden="true" />
        Processing
      </span>
    );
  }
  if (doc.status === 'failed') {
    return (
      <span className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-error">
        <span className="w-2 h-2 rounded-full bg-light-error" aria-hidden="true" />
        Failed
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-tertiary">
      <span className="w-2 h-2 rounded-full bg-light-tertiary" aria-hidden="true" />
      Indexed
    </span>
  );
}

export default function Sidebar({
  open,
  onClose,
  user,
  documents,
  chats,
  activeChatId,
  onNewChat,
  onSelectChat,
  onDeleteChat,
  onOpenUpload,
  onPreviewDocument,
  onDeleteDocument,
  onSummarizeDocument,
  onLogout,
  summarizingId,
}) {
  const [filter, setFilter] = useState('');
  const filteredDocs = documents.filter((doc) =>
    !filter.trim() || doc.filename.toLowerCase().includes(filter.trim().toLowerCase())
  );

  return (
    <>
      <div
        className={`fixed inset-0 z-40 bg-light-scrim/40 lg:hidden ${open ? 'block' : 'hidden'}`}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 w-[260px] flex flex-col bg-light-surface-container-low border-r border-light-outline-variant p-gutter-lg gap-gutter-lg transform transition-transform duration-surface-enter lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Uploaded documents"
      >
        <div className="flex items-center justify-between gap-gutter-sm">
          <h2 className="font-title text-title-md text-light-on-surface">Sources</h2>
          <span className="inline-flex items-center justify-center px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container-high text-light-on-surface font-mono text-mono-sm tabular-nums">
            {documents.length}
          </span>
        </div>

        <label className="flex flex-col gap-gutter-xs w-full">
          <span className="sr-only">Filter sources</span>
          <div className="relative flex items-center">
            <span className="material-symbols-outlined absolute left-3 text-title-lg text-light-on-surface-variant pointer-events-none" aria-hidden="true">
              search
            </span>
            <input
              type="search"
              placeholder="Filter files..."
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="w-full rounded bg-light-surface-container-lowest border border-light-outline-variant pl-10 pr-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
            />
          </div>
        </label>

        <ul className="flex flex-col gap-gutter-sm overflow-y-auto flex-1 min-h-0">
          {filteredDocs.length === 0 && (
            <li>
              <button
                type="button"
                onClick={onOpenUpload}
                className="w-full text-left rounded bg-light-surface-container-lowest border border-dashed border-light-outline-variant p-gutter-md flex flex-col gap-gutter-xs hover:border-light-secondary transition-colors"
              >
                <span className="font-title text-title-sm text-light-on-surface">Upload your first document</span>
                <span className="font-body text-body-sm text-light-on-surface-variant">PDF, image, TXT or Markdown</span>
              </button>
            </li>
          )}
          {filteredDocs.map((doc) => (
            <li key={doc.id}>
              <div className={`w-full text-left rounded bg-light-surface-container-lowest border p-gutter-md flex flex-col gap-gutter-xs transition-colors ${
                doc.status === 'failed' ? 'border-light-error' : 'border-light-outline-variant hover:border-light-secondary'
              }`}>
                <div className="flex items-center justify-between gap-gutter-sm">
                  <DocIcon doc={doc} />
                  <DocStatus doc={doc} />
                </div>
                <button
                  type="button"
                  onClick={() => onPreviewDocument?.(doc, 1)}
                  className="text-left font-title text-title-sm text-light-on-surface truncate"
                  title={doc.filename}
                >
                  {truncate(doc.filename, 34)}
                </button>
                <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
                  {doc.status === 'ready'
                    ? `${doc.page_count} page${doc.page_count === 1 ? '' : 's'} • ${doc.chunk_count} chunks`
                    : doc.status === 'processing'
                      ? 'Processing…'
                      : 'Failed'}
                </span>
                <div className="flex items-center gap-gutter-xs mt-gutter-xs">
                  <button
                    type="button"
                    onClick={() => onPreviewDocument?.(doc, 1)}
                    className="inline-flex items-center justify-center w-7 h-7 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container"
                    aria-label={`Preview ${doc.filename}`}
                    title="Preview"
                  >
                    <span className="material-symbols-outlined text-title-sm" aria-hidden="true">visibility</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onSummarizeDocument?.(doc)}
                    disabled={doc.status !== 'ready' || summarizingId === doc.id}
                    className="inline-flex items-center justify-center w-7 h-7 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container disabled:opacity-40"
                    aria-label={`Summarize ${doc.filename}`}
                    title="Summarize"
                  >
                    <span className="material-symbols-outlined text-title-sm" aria-hidden="true">
                      {summarizingId === doc.id ? 'progress_activity' : 'auto_awesome'}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteDocument?.(doc)}
                    className="inline-flex items-center justify-center w-7 h-7 rounded bg-light-surface-container-low text-light-error border border-light-outline-variant hover:bg-light-error-container"
                    aria-label={`Delete ${doc.filename}`}
                    title="Delete"
                  >
                    <span className="material-symbols-outlined text-title-sm" aria-hidden="true">delete</span>
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ul>

        {chats.length > 0 && (
          <div className="flex flex-col gap-gutter-sm border-t border-light-outline-variant pt-gutter-md">
            <div className="flex items-center justify-between">
              <h3 className="font-title text-title-sm text-light-on-surface">Recent chats</h3>
              <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">{chats.length}</span>
            </div>
            <ul className="flex flex-col gap-gutter-xs max-h-40 overflow-y-auto">
              {chats.map((chat) => (
                <li key={chat.id}>
                  <button
                    type="button"
                    onClick={() => onSelectChat?.(chat)}
                    className={`w-full text-left px-gutter-sm py-gutter-xs rounded font-body text-body-sm truncate ${
                      activeChatId === chat.id
                        ? 'bg-light-primary-container text-light-on-primary'
                        : 'text-light-on-surface-variant hover:bg-light-surface-container-low'
                    }`}
                    title={chat.title}
                  >
                    {truncate(chat.title, 34)}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="flex items-center gap-gutter-md pt-gutter-md border-t border-light-outline-variant">
          <span className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-light-primary-container text-light-on-primary font-label text-label-md">
            {user?.name?.slice(0, 2)?.toUpperCase() || 'AR'}
          </span>
          <div className="min-w-0 flex-1">
            <p className="font-title text-title-sm text-light-on-surface truncate">{user?.name || 'User'}</p>
            <p className="font-body text-body-sm text-light-on-surface-variant truncate">{user?.email}</p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container"
            aria-label="Sign out"
            title="Sign out"
          >
            <span className="material-symbols-outlined text-title-sm" aria-hidden="true">logout</span>
          </button>
        </div>

        <button
          type="button"
          onClick={onOpenUpload}
          className="shrink-0 inline-flex items-center justify-center gap-gutter-sm px-gutter-md sm:px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors"
        >
          <span className="material-symbols-outlined text-title-lg" aria-hidden="true">upload_file</span>
          <span className="font-label text-label-lg">Upload</span>
        </button>
      </aside>
    </>
  );
}