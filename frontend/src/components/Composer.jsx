import { useEffect, useRef, useState } from 'react';
import { Loader2, Send, Paperclip, Layers, ChevronDown, Check, Sparkles } from 'lucide-react';
import { MODES, MODE_MAP, STYLES, SUBJECTS, scopeLabel, truncate } from '../utils.js';

export default function Composer({
  draft,
  onDraftChange,
  mode,
  onModeChange,
  style,
  onStyleChange,
  subject = 'general',
  onSubjectChange,
  onSend,
  onOpenUpload,
  documents,
  selectedDocIds,
  onScopeChange,
  sending,
}) {
  const textareaRef = useRef(null);
  const scopeRef = useRef(null);
  const [scopeOpen, setScopeOpen] = useState(false);

  const readyDocs = documents.filter((doc) => doc.status === 'ready');
  const modeInfo = MODE_MAP[mode] || MODES[0];

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 170)}px`;
  }, [draft]);

  useEffect(() => {
    if (!scopeOpen) return undefined;
    function handlePointer(event) {
      if (scopeRef.current && !scopeRef.current.contains(event.target)) setScopeOpen(false);
    }
    function handleKey(event) {
      if (event.key === 'Escape') setScopeOpen(false);
    }
    document.addEventListener('mousedown', handlePointer);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handlePointer);
      document.removeEventListener('keydown', handleKey);
    };
  }, [scopeOpen]);

  function submit() {
    if (sending || !draft.trim()) return;
    setScopeOpen(false);
    onSend();
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent?.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  function toggleDocument(id) {
    const next = selectedDocIds.includes(id)
      ? selectedDocIds.filter((item) => item !== id)
      : [...selectedDocIds, id];
    onScopeChange(next);
  }

  const scopeActive = selectedDocIds.length > 0;

  return (
    <div className="flex flex-col gap-gutter-sm">
      <form
        className="flex flex-col gap-gutter-sm"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <div className="flex flex-wrap items-center gap-gutter-xs">
          {MODES.map((item) => {
            const Icon = item.icon;
            return (
              <button
                type="button"
                key={item.id}
                onClick={() => onModeChange(item.id)}
                disabled={sending}
                title={item.helper}
                className={`inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full border font-label text-label-md transition-colors ${
                  mode === item.id
                    ? 'bg-light-primary text-light-on-primary border-light-primary'
                    : 'bg-light-surface-container-low text-light-on-surface-variant border-light-outline-variant hover:border-light-secondary'
                }`}
              >
                <Icon size={14} />
                {item.label}
              </button>
            );
          })}
        </div>

        {mode === 'explain' && (
          <div className="flex flex-wrap items-center gap-gutter-xs">
            <span className="font-label text-label-sm text-light-on-surface-variant">Subject</span>
            {SUBJECTS.map((item) => (
              <button
                type="button"
                key={item.id}
                onClick={() => onSubjectChange?.(item.id)}
                disabled={sending}
                className={`px-gutter-sm py-gutter-xs rounded-full border font-label text-label-md transition-colors ${
                  subject === item.id
                    ? 'bg-light-primary text-light-on-primary border-light-primary'
                    : 'bg-light-surface-container-low text-light-on-surface-variant border-light-outline-variant hover:border-light-secondary'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-gutter-xs">
          <span className="font-label text-label-sm text-light-on-surface-variant">Answer style</span>
          {STYLES.map((item) => (
            <button
              type="button"
              key={item.id}
              onClick={() => onStyleChange?.(item.id)}
              disabled={sending}
              className={`px-gutter-sm py-gutter-xs rounded-full border font-label text-label-md transition-colors ${
                style === item.id
                  ? 'bg-light-secondary-container text-light-on-secondary-container border-light-secondary'
                  : 'bg-light-surface-container-low text-light-on-surface-variant border-light-outline-variant hover:border-light-secondary'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="flex items-end gap-gutter-sm">
          <textarea
            ref={textareaRef}
            rows={1}
            value={draft}
            onChange={(event) => onDraftChange(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={modeInfo.placeholder}
            aria-label="Message"
            maxLength={8000}
            disabled={sending}
            className="flex-1 rounded bg-light-surface-container-low border border-light-outline-variant px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary resize-none"
          />
          <button
            type="submit"
            disabled={sending || !draft.trim()}
            aria-label="Send message"
            className="inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container disabled:opacity-50"
          >
            {sending ? <Loader2 size={18} className="animate-spin" /> : <Send size={18} />}
            <span className="font-label text-label-lg">Ask</span>
          </button>
        </div>

        <div className="flex items-center justify-between gap-gutter-sm">
          <div className="flex items-center gap-gutter-sm">
            <button
              type="button"
              onClick={onOpenUpload}
              disabled={sending}
              className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface-container-low text-light-on-surface font-label text-label-md hover:bg-light-surface-container"
            >
              <Paperclip size={14} />
              Attach
            </button>

            <div className="relative" ref={scopeRef}>
              <button
                type="button"
                onClick={() => setScopeOpen((v) => !v)}
                disabled={sending}
                className={`inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded border font-label text-label-md ${
                  scopeActive
                    ? 'bg-light-secondary-container text-light-on-secondary-container border-light-secondary'
                    : 'bg-light-surface-container-low text-light-on-surface-variant border-light-outline-variant'
                }`}
              >
                <Layers size={14} />
                <span className="truncate max-w-[140px]">{scopeLabel(documents, selectedDocIds)}</span>
                <ChevronDown size={14} className={scopeOpen ? 'rotate-180' : ''} />
              </button>

              {scopeOpen && (
                <div className="absolute bottom-full mb-2 left-0 w-72 rounded-md bg-light-surface-container-lowest border border-light-outline-variant shadow-lg p-gutter-md flex flex-col gap-gutter-sm z-20">
                  <div className="flex items-center justify-between">
                    <span className="font-label text-label-md text-light-on-surface">Chat with</span>
                    <button type="button" onClick={() => setScopeOpen(false)} className="font-label text-label-md text-light-secondary">
                      Done
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => onScopeChange([])}
                    className={`flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded ${
                      !scopeActive ? 'bg-light-surface-container-low' : 'hover:bg-light-surface-container-low'
                    }`}
                  >
                    <span className={`w-4 h-4 rounded border flex items-center justify-center ${!scopeActive ? 'bg-light-primary border-light-primary text-light-on-primary' : 'border-light-outline-variant'}`}>
                      {!scopeActive && <Check size={12} />}
                    </span>
                    <span className="flex flex-col">
                      <strong className="font-title text-title-sm text-light-on-surface">All ready documents</strong>
                      <small className="font-body text-body-sm text-light-on-surface-variant">Includes future uploads</small>
                    </span>
                  </button>
                  <div className="border-t border-light-outline-variant pt-gutter-sm">
                    <span className="font-label text-label-sm text-light-on-surface-variant">Or pick specific documents</span>
                  </div>
                  {readyDocs.length === 0 ? (
                    <p className="font-body text-body-sm text-light-on-surface-variant">No ready documents yet.</p>
                  ) : (
                    <div className="flex flex-col gap-gutter-xs max-h-48 overflow-y-auto">
                      {readyDocs.map((doc) => {
                        const checked = selectedDocIds.includes(doc.id);
                        return (
                          <button
                            type="button"
                            key={doc.id}
                            onClick={() => toggleDocument(doc.id)}
                            className={`flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded ${
                              checked ? 'bg-light-surface-container-low' : 'hover:bg-light-surface-container-low'
                            }`}
                          >
                            <span className={`w-4 h-4 rounded border flex items-center justify-center ${checked ? 'bg-light-primary border-light-primary text-light-on-primary' : 'border-light-outline-variant'}`}>
                              {checked && <Check size={12} />}
                            </span>
                            <span className="flex flex-col min-w-0">
                              <strong className="font-title text-title-sm text-light-on-surface truncate">{truncate(doc.filename, 32)}</strong>
                              <small className="font-body text-body-sm text-light-on-surface-variant">
                                {doc.page_count} page{doc.page_count === 1 ? '' : 's'} · {doc.chunk_count} chunks
                              </small>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>

          <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
            Scope: {scopeLabel(documents, selectedDocIds)}
          </span>
        </div>
      </form>
    </div>
  );
}