import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { timeAgo, truncate } from '../utils.js';

export default function ChatHistory({ chats, onOpenChat, onBack }) {
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState(chats[0]?.id || null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(false);

  const filtered = chats.filter((chat) =>
    !query.trim() || chat.title.toLowerCase().includes(query.trim().toLowerCase())
  );

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    api
      .getChat(selectedId)
      .then((data) => {
        if (!cancelled) setDetail(data);
      })
      .catch(() => {
        if (!cancelled) setDetail(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const messages = detail?.messages || [];
  const lastUser = [...messages].reverse().find((m) => m.role === 'user');
  const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant');
  const sourceCount = lastAssistant?.citations?.length || 0;

  return (
    <main className="flex-1 w-full max-w-6xl mx-auto px-page-margin py-section flex flex-col gap-gutter-xl">
      <section className="flex flex-col md:flex-row md:items-end justify-between gap-gutter-lg">
        <div className="flex flex-col gap-gutter-xs">
          <h1 className="font-headline text-headline-lg-mobile md:text-headline-lg text-light-on-surface">Chat History</h1>
          <p className="font-body text-body-md text-light-on-surface-variant max-w-prose">
            Review past Q&amp;A sessions with preserved source citations and reopen any thread in the Workspace.
          </p>
        </div>
        <label className="flex flex-col w-full md:max-w-xs">
          <span className="sr-only">Search conversations</span>
          <div className="relative flex items-center">
            <span className="material-symbols-outlined absolute left-3 text-title-lg text-light-on-surface-variant pointer-events-none" aria-hidden="true">search</span>
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search past questions..."
              className="w-full rounded bg-light-surface-container-lowest border border-light-outline-variant pl-10 pr-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
            />
          </div>
        </label>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_420px] gap-gutter-xl items-start">
        <section aria-label="Past conversations" className="flex flex-col gap-gutter-md">
          {filtered.length === 0 ? (
            <div className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-lg">
              <p className="font-body text-body-md text-light-on-surface-variant">No conversations yet.</p>
            </div>
          ) : (
            filtered.map((chat) => (
              <div
                key={chat.id}
                role="button"
                tabIndex={0}
                onClick={() => setSelectedId(chat.id)}
                className={`w-full rounded-md bg-light-surface-container-lowest border p-gutter-lg cursor-pointer flex flex-col gap-gutter-sm transition-colors ${
                  selectedId === chat.id ? 'border-light-primary' : 'border-light-outline-variant hover:border-light-secondary'
                }`}
              >
                <header className="flex items-start justify-between gap-gutter-md">
                  <h2 className="font-title text-title-lg text-light-on-surface">{chat.title}</h2>
                  <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums shrink-0">
                    {timeAgo(chat.updated_at)}
                  </span>
                </header>
                <p className="font-body text-body-md text-light-on-surface-variant text-pretty">
                  {truncate(chat.title, 80)}
                </p>
                <footer className="flex flex-wrap items-center justify-between gap-gutter-sm pt-gutter-xs">
                  <div className="flex flex-wrap items-center gap-gutter-xs">
                    <span className="px-gutter-sm py-gutter-xs rounded-sm bg-light-secondary-container text-light-on-secondary-container font-mono text-mono-sm tabular-nums">
                      {chat.message_count || 0} messages
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onOpenChat?.(chat);
                    }}
                    className="font-label text-label-md text-light-primary hover:underline"
                  >
                    Reopen in workspace
                  </button>
                </footer>
              </div>
            ))
          )}
        </section>

        <aside aria-label="Conversation preview" className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl flex flex-col gap-gutter-lg">
          <header className="flex flex-col gap-gutter-xs border-b border-light-outline-variant pb-gutter-md">
            <span className="font-mono text-mono-sm text-light-secondary">GET /chats/{selectedId || '…'}</span>
            <h2 className="font-headline text-headline-sm text-light-on-surface">
              {detail?.title || 'Select a conversation'}
            </h2>
            <p className="font-body text-body-sm text-light-on-surface-variant">
              {detail ? `${detail.message_count || 0} messages` : 'Preview appears here'}
            </p>
          </header>

          {loading ? (
            <p className="font-body text-body-md text-light-on-surface-variant">Loading…</p>
          ) : detail ? (
            <div className="flex flex-col gap-gutter-md">
              {lastUser && (
                <div className="rounded bg-light-surface-container-low p-gutter-md">
                  <p className="font-title text-title-sm text-light-on-surface text-pretty">{lastUser.content}</p>
                </div>
              )}
              {lastAssistant && (
                <div className="rounded border border-light-outline-variant p-gutter-md">
                  <p className="font-body text-body-md text-light-on-surface-variant text-pretty">{lastAssistant.content}</p>
                </div>
              )}
              {sourceCount > 0 && (
                <span className="px-gutter-sm py-gutter-xs rounded-sm bg-light-secondary-container text-light-on-secondary-container font-mono text-mono-sm tabular-nums self-start">
                  {sourceCount} sources
                </span>
              )}
            </div>
          ) : (
            <p className="font-body text-body-md text-light-on-surface-variant">Select a conversation to preview.</p>
          )}

          <button
            type="button"
            disabled={!selectedId}
            onClick={() => {
              const chat = chats.find((c) => c.id === selectedId);
              if (chat) onOpenChat?.(chat);
            }}
            className="w-full inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors disabled:opacity-60"
          >
            <span className="font-label text-label-lg">Continue in workspace</span>
            <span className="material-symbols-outlined text-title-md" aria-hidden="true">arrow_forward</span>
          </button>
        </aside>
      </div>
    </main>
  );
}