import { useEffect, useRef } from 'react';
import { Loader2 } from 'lucide-react';
import CitationCard from './CitationCard.jsx';
import Composer from './Composer.jsx';
import MarkdownContent from './MarkdownContent.jsx';
import { MODES, MODE_MAP, SUGGESTIONS, formatTime, scopeLabel } from '../utils.js';

function ModeTag({ mode }) {
  const info = MODE_MAP[mode] || MODES[0];
  return (
    <span className="inline-flex items-center gap-gutter-xs px-gutter-xs py-0.5 rounded-sm bg-light-surface-container-low text-light-primary font-label text-label-md">
      {info.label}
    </span>
  );
}

function UserMessage({ message }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-md bg-light-primary text-light-on-primary px-gutter-lg py-gutter-md">
        <p className="font-body text-body-md text-pretty">{message.content}</p>
      </div>
    </div>
  );
}

function AssistantMessage({ message, onOpenCitation, onPickSuggestion }) {
  const meta = message.meta || {};
  const citations = message.citations || [];
  const citationsById = Object.fromEntries(citations.map((citation) => [citation.id, citation]));
  const generalKnowledge = Boolean(meta.general_knowledge);

  return (
    <div className="flex flex-col gap-gutter-md">
      <div className="rounded-md bg-light-surface-container-low border border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-md">
        <div className="flex items-center justify-between gap-gutter-sm">
          <span className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-primary">
            <span className="material-symbols-outlined text-title-sm" aria-hidden="true">
              {generalKnowledge ? 'psychology' : 'verified'}
            </span>
            {generalKnowledge ? 'General AI Explanation' : 'Source-Verified Answer'}
          </span>
          {!generalKnowledge && (
            <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
              {citations.length} source{citations.length === 1 ? '' : 's'}
            </span>
          )}
        </div>
        {generalKnowledge && (
          <div className="flex items-start gap-gutter-xs rounded border border-light-tertiary bg-light-surface-container-lowest px-gutter-md py-gutter-sm">
            <span className="material-symbols-outlined text-title-sm text-light-tertiary" aria-hidden="true">info</span>
            <span className="font-body text-body-sm text-light-on-surface">
              <strong>Not from your files.</strong> This explanation comes from the AI&apos;s general knowledge,
              not from your documents. Check it before you rely on it.
            </span>
          </div>
        )}
        <div className="font-body text-body-md text-light-on-surface text-pretty">
          <MarkdownContent
            content={message.content}
            citationIds={Object.keys(citationsById)}
            onCitationClick={(id) => {
              const citation = citationsById[id];
              if (citation) onOpenCitation?.(citation);
            }}
          />
        </div>
        {meta.fallback && (
          <div className="flex items-center gap-gutter-xs text-light-error font-label text-label-md">
            <span className="material-symbols-outlined text-title-sm" aria-hidden="true">error</span>
            No supporting evidence found
          </div>
        )}
        {meta.citation_warning && !meta.fallback && (
          <div className="flex items-start gap-gutter-xs text-light-tertiary font-body text-body-sm">
            <span className="material-symbols-outlined text-title-sm" aria-hidden="true">warning</span>
            <span>The model did not attach a verified citation to this answer.</span>
          </div>
        )}
      </div>
      {citations.length > 0 && (
        <div className="flex flex-col gap-gutter-sm">
          <span className="font-label text-label-md text-light-on-surface-variant">Retrieved citations</span>
          <div className="flex flex-col gap-gutter-sm">
            {citations.map((citation) => (
              <CitationCard key={citation.id} citation={citation} onClick={(item) => onOpenCitation?.(item)} />
            ))}
          </div>
        </div>
      )}
      {Array.isArray(meta.follow_ups) && meta.follow_ups.length > 0 && (
        <div className="flex flex-col gap-gutter-xs">
          <span className="font-label text-label-md text-light-on-surface-variant">Follow-up questions</span>
          <div className="flex flex-wrap gap-gutter-xs">
            {meta.follow_ups.map((question, index) => (
              <button
                type="button"
                key={index}
                onClick={() => onPickSuggestion?.(question, 'qa')}
                className="text-left px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container-low border border-light-outline-variant hover:border-light-secondary font-body text-body-sm text-light-on-surface"
              >
                {question}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function PendingExchange({ pending }) {
  return (
    <>
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-md bg-light-primary text-light-on-primary px-gutter-lg py-gutter-md">
          <p className="font-body text-body-md text-pretty">{pending.content}</p>
        </div>
      </div>
      <div className="rounded-md bg-light-surface-container-low border border-light-outline-variant p-gutter-lg">
        <span className="font-body text-body-md text-light-on-surface-variant">Thinking…</span>
      </div>
    </>
  );
}

function EmptyState({ documents, selectedDocIds, status, onOpenUpload, onPickSuggestion }) {
  const readyDocs = documents.filter((doc) => doc.status === 'ready');
  const engineReady = Boolean(status?.llm_configured);

  return (
    <div className="flex flex-col gap-gutter-lg">
      <div>
        <span className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded bg-light-surface-container-low text-light-primary font-label text-label-md">
          <span className="material-symbols-outlined text-title-sm" aria-hidden="true">auto_awesome</span>
          Multimodal RAG workspace
        </span>
        <h2 className="font-headline text-headline-md text-light-on-surface mt-gutter-md">
          Ask across every page, table &amp; chart.
        </h2>
        <p className="font-body text-body-md text-light-on-surface-variant mt-gutter-sm max-w-prose">
          Upload PDFs, scans, images and reports. Answers come with clickable sources.
        </p>
        <p className="font-body text-body-sm text-light-on-surface-variant mt-gutter-sm max-w-prose">
          Tip: pick <strong>Explain</strong> to paste a maths sum or topic. It works even when the topic is not in your files.
        </p>
      </div>

      <div className="grid grid-cols-3 gap-gutter-sm">
        <div className="rounded bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md">
          <strong className="font-headline text-headline-sm text-light-on-surface">{readyDocs.length}</strong>
          <span className="block font-body text-body-sm text-light-on-surface-variant">ready docs</span>
        </div>
        <div className="rounded bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md">
          <strong className="font-headline text-headline-sm text-light-on-surface">
            {readyDocs.reduce((s, d) => s + (d.chunk_count || 0), 0)}
          </strong>
          <span className="block font-body text-body-sm text-light-on-surface-variant">chunks</span>
        </div>
        <div className="rounded bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md">
          <strong className={`font-headline text-headline-sm ${engineReady ? 'text-light-tertiary' : 'text-light-error'}`}>
            {engineReady ? 'On' : 'Off'}
          </strong>
          <span className="block font-body text-body-sm text-light-on-surface-variant">AI</span>
        </div>
      </div>

      {readyDocs.length === 0 ? (
        <div className="rounded-md border border-light-outline-variant bg-light-surface-container-low p-gutter-lg flex flex-col gap-gutter-md">
          <p className="font-body text-body-md text-light-on-surface">Start with a document to begin.</p>
          <button
            type="button"
            onClick={onOpenUpload}
            className="shrink-0 inline-flex items-center justify-center gap-gutter-sm px-gutter-md py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container"
          >
            <span className="material-symbols-outlined text-title-lg" aria-hidden="true">upload_file</span>
            Upload document
          </button>
        </div>
      ) : (
        <div className="rounded-md bg-light-surface-container-low border border-light-outline-variant p-gutter-md">
          <span className="font-body text-body-sm text-light-on-surface-variant">
            Chatting with <strong>{scopeLabel(documents, selectedDocIds)}</strong>.
          </span>
        </div>
      )}

      <div className="flex flex-col gap-gutter-sm">
        <span className="font-label text-label-md text-light-on-surface-variant">Try one of these</span>
        <div className="grid grid-cols-1 gap-gutter-sm">
          {SUGGESTIONS.map((suggestion) => {
            const info = MODE_MAP[suggestion.mode];
            return (
              <button
                type="button"
                key={suggestion.mode}
                onClick={() => onPickSuggestion(suggestion.prompt, suggestion.mode)}
                className="text-left rounded bg-light-surface-container-lowest border border-light-outline-variant p-gutter-md hover:border-light-secondary transition-colors"
              >
                <strong className="font-title text-title-sm text-light-on-surface block">{suggestion.title}</strong>
                <span className="font-body text-body-sm text-light-on-surface-variant">{suggestion.prompt}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export default function ChatWorkspace({
  activeChat,
  documents,
  selectedDocIds,
  status,
  sending,
  pending,
  loadingChat,
  draft,
  onDraftChange,
  mode,
  onModeChange,
  answerStyle,
  onStyleChange,
  subject,
  onSubjectChange,
  onSend,
  onOpenSidebar,
  onOpenAssistant,
  onOpenUpload,
  onOpenCitation,
  onPickSuggestion,
  onScopeChange,
  onClose,
  onNewChat,
}) {
  const scrollRef = useRef(null);
  const messages = activeChat?.messages || [];

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
  }, [activeChat?.id, messages.length, sending]);

  return (
    <section className="flex flex-col bg-light-surface-container-lowest border-l border-light-outline-variant min-h-0">
      <header className="px-gutter-lg py-gutter-md border-b border-light-outline-variant flex items-center justify-between gap-gutter-sm">
        <div className="min-w-0">
          <h2 className="font-title text-title-md text-light-on-surface truncate">{activeChat?.title || 'New conversation'}</h2>
          <p className="font-body text-body-sm text-light-on-surface-variant">Hybrid RAG • Groq</p>
        </div>
        <div className="flex items-center gap-gutter-sm">
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              className="lg:hidden inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low text-light-on-surface border border-light-outline-variant"
              aria-label="Close chat"
            >
              <span className="material-symbols-outlined text-title-sm" aria-hidden="true">close</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => onNewChat?.()}
            className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded border border-light-outline-variant bg-light-surface-container-low hover:bg-light-surface-container text-light-on-surface font-label text-label-md"
          >
            <span className="material-symbols-outlined text-title-sm" aria-hidden="true">add_comment</span>
            New chat
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto p-gutter-lg flex flex-col gap-gutter-lg" ref={scrollRef}>
        {loadingChat ? (
          <div className="flex items-center justify-center gap-gutter-sm py-gutter-xl text-light-on-surface-variant">
            <Loader2 className="animate-spin" size={20} />
            <span>Opening conversation…</span>
          </div>
        ) : messages.length === 0 && !sending ? (
          <EmptyState
            documents={documents}
            selectedDocIds={selectedDocIds}
            status={status}
            onOpenUpload={onOpenUpload}
            onPickSuggestion={onPickSuggestion}
          />
        ) : (
          <div className="flex flex-col gap-gutter-lg">
            {messages.map((message) =>
              message.role === 'user' ? (
                <UserMessage key={message.id} message={message} />
              ) : (
                <AssistantMessage
                  key={message.id}
                  message={message}
                  onOpenCitation={onOpenCitation}
                  onPickSuggestion={onPickSuggestion}
                />
              )
            )}
            {sending && pending && <PendingExchange pending={pending} />}
          </div>
        )}
      </div>

      <div className="p-gutter-lg border-t border-light-outline-variant bg-light-surface-container-lowest flex flex-col gap-gutter-sm">
        <div className="flex flex-wrap items-center gap-gutter-xs">
          <button
            type="button"
            onClick={() => onPickSuggestion?.('Summarize the key points', 'summarize')}
            className="px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container-low border border-light-outline-variant hover:border-light-secondary font-label text-label-md text-light-on-surface-variant hover:text-light-on-surface"
          >
            Summarize
          </button>
          <button
            type="button"
            onClick={() => onPickSuggestion?.('Compare the documents', 'compare')}
            className="px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container-low border border-light-outline-variant hover:border-light-secondary font-label text-label-md text-light-on-surface-variant hover:text-light-on-surface"
          >
            Compare
          </button>
        </div>
        <Composer
          draft={draft}
          onDraftChange={onDraftChange}
          mode={mode}
          onModeChange={onModeChange}
          style={answerStyle}
          onStyleChange={onStyleChange}
          subject={subject}
          onSubjectChange={onSubjectChange}
          onSend={onSend}
          onOpenUpload={onOpenUpload}
          documents={documents}
          selectedDocIds={selectedDocIds}
          onScopeChange={onScopeChange}
          sending={sending}
        />
      </div>
    </section>
  );
}