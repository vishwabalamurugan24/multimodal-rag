import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api.js';
import { truncate } from './utils.js';
import ChatWorkspace from './components/ChatWorkspace.jsx';
import ChatHistory from './components/ChatHistory.jsx';
import DocumentsPage from './components/DocumentsPage.jsx';
import DocumentPreview from './components/DocumentPreview.jsx';
import Sidebar from './components/Sidebar.jsx';
import Toasts from './components/Toasts.jsx';
import UploadModal from './components/UploadModal.jsx';

const TAB_BY_CHUNK_TYPE = {
  table: 'tables',
  chart: 'visuals',
  diagram: 'visuals',
  image: 'visuals',
  photo: 'visuals',
};

function previewSnapshot(preview) {
  if (!preview) return null;
  return { documentId: preview.documentId, page: preview.page || 1, tab: preview.tab || 'extracted' };
}

export default function App() {
  const [status, setStatus] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [chats, setChats] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [activeChat, setActiveChat] = useState(null);
  const [selectedDocIds, setSelectedDocIds] = useState([]);
  const [loadingChat, setLoadingChat] = useState(false);
  const [draft, setDraft] = useState('');
  const [mode, setMode] = useState('qa');
  const [answerStyle, setAnswerStyle] = useState('default');
  const [subject, setSubject] = useState('general');
  const [sending, setSending] = useState(false);
  const [pending, setPending] = useState(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [summarizingId, setSummarizingId] = useState(null);
  const [view, setView] = useState('workspace');
  const [toasts, setToasts] = useState([]);
  const [headerHeight, setHeaderHeight] = useState(0);
  const toastSeq = useRef(0);
  const navRef = useRef({ view: 'workspace', preview: null });
  const headerRef = useRef(null);

  const addToast = useCallback((message, type = 'info') => {
    const id = ++toastSeq.current;
    setToasts((previous) => [...previous.slice(-3), { id, message, type }]);
    window.setTimeout(() => {
      setToasts((previous) => previous.filter((toast) => toast.id !== id));
    }, type === 'error' ? 7000 : 4500);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((previous) => previous.filter((toast) => toast.id !== id));
  }, []);

  const navigate = useCallback((patch) => {
    const next = { ...navRef.current, ...patch };
    navRef.current = next;
    if (typeof window !== 'undefined' && window.history?.pushState) {
      window.history.pushState({ folioNav: true, ...next }, '');
    }
  }, []);

  // Keep mobile panels below the header so the Sources / Viewer / Chat tabs stay usable.
  useEffect(() => {
    const el = headerRef.current;
    if (!el) return undefined;
    const update = () => setHeaderHeight(Math.round(el.getBoundingClientRect().height));
    update();
    let observer;
    if (typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(update);
      observer.observe(el);
    }
    window.addEventListener('resize', update);
    return () => {
      if (observer) observer.disconnect();
      window.removeEventListener('resize', update);
    };
  }, []);

  // Browser Back and Forward move between the in-app pages and previews.
  useEffect(() => {
    navRef.current = { view: 'workspace', preview: null };
    if (typeof window !== 'undefined' && window.history?.replaceState) {
      window.history.replaceState({ folioNav: true, view: 'workspace', preview: null }, '');
    }
    function handlePopState(event) {
      const state = event.state;
      if (!state || !state.folioNav) return;
      const nextView = state.view === 'documents' || state.view === 'history' ? state.view : 'workspace';
      const nextPreview = state.preview && state.preview.documentId ? state.preview : null;
      navRef.current = { view: nextView, preview: nextPreview };
      setView(nextView);
      setPreview(nextPreview ? { ...nextPreview, stamp: Date.now() } : null);
      setSidebarOpen(false);
      setPanelOpen(false);
    }
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const data = await api.status();
      setStatus(data);
    } catch {
      /* Backend may be starting or offline; the UI handles a null status. */
    }
  }, []);

  useEffect(() => {
    refreshStatus();
    const interval = window.setInterval(refreshStatus, 30000);
    return () => window.clearInterval(interval);
  }, [refreshStatus]);

  // Load documents and chats on mount
  useEffect(() => {
    (async () => {
      try {
        const [docs, chatList] = await Promise.all([api.listDocuments(), api.listChats()]);
        setDocuments(Array.isArray(docs) ? docs : []);
        setChats(Array.isArray(chatList) ? chatList : []);

        if (chatList.length > 0) {
          const first = chatList[0];
          setActiveChatId(first.id);
          const readyIds = new Set(docs.filter((doc) => doc.status === 'ready').map((doc) => doc.id));
          setSelectedDocIds((first.document_ids || []).filter((id) => readyIds.has(id)));
          try {
            const detail = await api.getChat(first.id);
            setActiveChat(detail);
            setSelectedDocIds((detail.document_ids || []).filter((id) => readyIds.has(id)));
          } catch {
            /* Keep the first chat selected in the sidebar; clicking retries loading. */
          }
        }
      } catch (error) {
        addToast(error?.message || 'Could not load your workspace. Check that the backend is running.', 'error');
      }
    })();
  }, [addToast]);

  function upsertChat(chat) {
    setChats((previous) => [chat, ...previous.filter((item) => item.id !== chat.id)]);
  }

  function goToView(nextView) {
    setSidebarOpen(false);
    setPanelOpen(false);
    if (nextView === view) return;
    setView(nextView);
    navigate({ view: nextView, preview: previewSnapshot(preview) });
  }

  function closePreview() {
    if (!preview) return;
    setPreview(null);
    navigate({ view, preview: null });
  }

  function showMobileSources() {
    if (view !== 'workspace') goToView('workspace');
    setPanelOpen(false);
    setSidebarOpen(true);
  }

  function showMobileViewer() {
    setSidebarOpen(false);
    setPanelOpen(false);
    if (view !== 'workspace') goToView('workspace');
  }

  function showMobileChat() {
    if (view !== 'workspace') goToView('workspace');
    setSidebarOpen(false);
    setPanelOpen(true);
  }

  function handleNewChat() {
    setActiveChatId(null);
    setActiveChat(null);
    setSelectedDocIds([]);
    setDraft('');
    setMode('qa');
    setAnswerStyle('default');
    setSubject('general');
    setSidebarOpen(false);
    setPanelOpen(false);
  }

  async function handleSelectChat(chat) {
    setSidebarOpen(false);
    setPanelOpen(false);
    if (activeChatId === chat.id && activeChat) return;
    setLoadingChat(true);
    try {
      const detail = await api.getChat(chat.id);
      const readyIds = new Set(documents.filter((doc) => doc.status === 'ready').map((doc) => doc.id));
      setActiveChatId(detail.id);
      setActiveChat(detail);
      setSelectedDocIds((detail.document_ids || []).filter((id) => readyIds.has(id)));
    } catch (error) {
      addToast(error.message || 'Could not open this chat.', 'error');
    } finally {
      setLoadingChat(false);
    }
  }

  async function handleDeleteChat(chat) {
    if (!window.confirm(`Delete the chat "${chat.title}"? This removes its messages.`)) return;
    try {
      await api.deleteChat(chat.id);
      setChats((previous) => previous.filter((item) => item.id !== chat.id));
      if (activeChatId === chat.id) {
        setActiveChatId(null);
        setActiveChat(null);
        setSelectedDocIds([]);
      }
      addToast('Chat deleted.', 'success');
    } catch (error) {
      addToast(error.message || 'Could not delete the chat.', 'error');
    }
  }

  async function handleScopeChange(ids) {
    const validIds = Array.from(new Set(ids)).filter((id) =>
      documents.some((doc) => doc.id === id && doc.status === 'ready')
    );
    setSelectedDocIds(validIds);
    if (!activeChatId) return;
    setActiveChat((previous) => (previous ? { ...previous, document_ids: validIds } : previous));
    try {
      const updated = await api.updateChat(activeChatId, { document_ids: validIds });
      setChats((previous) =>
        previous.map((chat) => (chat.id === updated.id ? { ...chat, document_ids: updated.document_ids } : chat))
      );
    } catch (error) {
      addToast(error.message || 'Could not update the chat scope.', 'error');
    }
  }

  async function handleSend() {
    const content = draft.trim();
    if (!content || sending) return;
    const chosenMode = mode;
    const chosenSubject = subject;
    const scopeAtSend = selectedDocIds;
    setDraft('');
    setSending(true);
    setPending({ content, mode: chosenMode });
    let chatId = activeChatId;
    let created = false;

    try {
      if (!chatId) {
        const chat = await api.createChat({ document_ids: scopeAtSend });
        created = true;
        chatId = chat.id;
        setActiveChatId(chat.id);
        setChats((previous) => [chat, ...previous.filter((item) => item.id !== chat.id)]);
      }

      const response = await api.sendMessage(chatId, {
        content,
        mode: chosenMode,
        style: answerStyle,
        subject: chosenMode === 'explain' ? chosenSubject : 'general',
        document_ids: scopeAtSend,
      });

      setActiveChat((previous) => {
        const base = created ? [] : previous?.id === response.chat.id ? previous.messages : [];
        return { ...response.chat, messages: [...base, response.user_message, response.assistant_message] };
      });
      setChats((previous) => [response.chat, ...previous.filter((item) => item.id !== response.chat.id)]);
      refreshStatus();
      // Load follow-up questions after the answer is shown. This does not block the reply.
      const answerChatId = response.chat.id;
      const answerId = response.assistant_message.id;
      api
        .getFollowUps(answerChatId, answerId)
        .then((data) => {
          const questions = data?.questions || [];
          if (!questions.length) return;
          setActiveChat((previous) => {
            if (!previous || previous.id !== answerChatId) return previous;
            return {
              ...previous,
              messages: (previous.messages || []).map((message) =>
                message.id === answerId
                  ? { ...message, meta: { ...(message.meta || {}), follow_ups: questions } }
                  : message
              ),
            };
          });
        })
        .catch(() => {});
    } catch (error) {
      addToast(error.message || 'The message could not be answered.', 'error');
      setDraft((current) => (current.trim() ? current : content));

      const readyIds = new Set(documents.filter((doc) => doc.status === 'ready').map((doc) => doc.id));
      let detail = null;
      if (chatId) {
        try {
          detail = await api.getChat(chatId);
        } catch {
          detail = null;
        }
      }

      if (created && detail && (detail.messages || []).length === 0) {
        try {
          await api.deleteChat(detail.id);
          setChats((previous) => previous.filter((item) => item.id !== detail.id));
          setActiveChatId(null);
          setActiveChat(null);
        } catch {
          setActiveChat(detail);
          setActiveChatId(detail.id);
          setChats((previous) => [detail, ...previous.filter((item) => item.id !== detail.id)]);
        }
        setSelectedDocIds(scopeAtSend);
      } else if (detail) {
        setActiveChat(detail);
        setActiveChatId(detail.id);
        setChats((previous) => [detail, ...previous.filter((item) => item.id !== detail.id)]);
        setSelectedDocIds((detail.document_ids || []).filter((id) => readyIds.has(id)));
      } else {
        setSelectedDocIds(scopeAtSend);
      }
    } finally {
      setSending(false);
      setPending(null);
    }
  }

  function handlePickSuggestion(prompt, nextMode) {
    setDraft(prompt);
    setMode(nextMode || 'qa');
  }

  function handleAskQuestion(question) {
    handlePickSuggestion(question, 'qa');
    addToast('Question added to the chat box. Press Ask to send it.', 'info');
  }

  function handleOpenPreview(doc, page = 1, tab = 'extracted') {
    const nextPreview = { documentId: doc.id, page: page || 1, tab, stamp: Date.now() };
    setPreview(nextPreview);
    setView('workspace');
    setSidebarOpen(false);
    navigate({ view: 'workspace', preview: previewSnapshot(nextPreview) });
  }

  function handleOpenCitation(citation) {
    const nextPreview = {
      documentId: citation.document_id,
      page: citation.page_number || 1,
      tab: TAB_BY_CHUNK_TYPE[citation.chunk_type] || 'extracted',
      stamp: Date.now(),
    };
    setPreview(nextPreview);
    setView('workspace');
    setPanelOpen(false);
    navigate({ view: 'workspace', preview: previewSnapshot(nextPreview) });
  }

  function handleUseInChat(detail) {
    handleScopeChange([detail.id]);
    closePreview();
    addToast(`Chat scope set to ${truncate(detail.filename, 40)}.`, 'info');
  }

  async function handleDeleteDocument(doc) {
    if (!window.confirm(`Delete "${doc.filename}"? Its pages, chunks and vectors will be removed from the knowledge base.`)) {
      return;
    }
    try {
      await api.deleteDocument(doc.id);
      const docs = await api.listDocuments();
      setDocuments(docs);
      const readyIds = new Set(docs.filter((item) => item.status === 'ready').map((item) => item.id));
      const nextScope = selectedDocIds.filter((id) => readyIds.has(id));
      setSelectedDocIds(nextScope);
      if (preview?.documentId === doc.id) closePreview();
      if (activeChatId) {
        setActiveChat((previous) => (previous ? { ...previous, document_ids: nextScope } : previous));
        try {
          const updated = await api.updateChat(activeChatId, { document_ids: nextScope });
          setChats((previous) =>
            previous.map((chat) => (chat.id === updated.id ? { ...chat, document_ids: updated.document_ids } : chat))
          );
        } catch {
          /* The next message will resolve the scope again on the server. */
        }
      }
      if (summarizingId === doc.id) setSummarizingId(null);
      addToast('Document deleted.', 'success');
      refreshStatus();
    } catch (error) {
      addToast(error.message || 'Could not delete the document.', 'error');
    }
  }

  function handleUploaded(doc) {
    setDocuments((previous) => {
      const exists = previous.some((item) => item.id === doc.id);
      return exists ? previous.map((item) => (item.id === doc.id ? doc : item)) : [doc, ...previous];
    });
    if (doc.status === 'ready') {
      addToast(`"${truncate(doc.filename, 34)}" is indexed and ready.`, 'success');
    } else {
      addToast(`"${truncate(doc.filename, 34)}": ${doc.error || 'processing failed.'}`, 'error');
    }
    refreshStatus();
  }

  async function handleSummarize(doc) {
    if (summarizingId) return;
    if (doc.status !== 'ready') {
      addToast('Wait until the document is ready, then summarize it.', 'info');
      return;
    }
    setSummarizingId(doc.id);
    closePreview();
    try {
      const response = await api.summarizeDocument(doc.id);
      setActiveChatId(response.chat.id);
      setActiveChat({ ...response.chat, messages: [response.user_message, response.assistant_message] });
      setSelectedDocIds([doc.id]);
      upsertChat(response.chat);
      setSidebarOpen(false);
      setPanelOpen(false);
      addToast('Summary ready.', 'success');
      refreshStatus();
    } catch (error) {
      addToast(error.message || 'Could not summarize this document.', 'error');
      try {
        const chatList = await api.listChats();
        setChats(chatList);
      } catch {
        /* Ignore refresh errors. */
      }
    } finally {
      setSummarizingId(null);
    }
  }

  const viewerTabActive = view === 'workspace' && !sidebarOpen && !panelOpen;
  const mobileTabClass = (active) =>
    `flex-1 py-gutter-xs px-gutter-sm rounded text-center font-label text-label-md ${
      active ? 'bg-light-surface-container-lowest text-light-primary' : 'text-light-on-surface-variant'
    }`;

  return (
    <div
      className="min-h-screen flex flex-col bg-light-surface text-light-on-surface font-body"
      style={{ '--app-header-h': `${headerHeight}px` }}
    >
      <header ref={headerRef} className="sticky top-0 z-30 bg-light-surface-container-lowest border-b border-light-outline-variant px-page-margin py-gutter-md">
        <div className="flex items-center justify-between gap-gutter-lg">
          <div className="flex items-center gap-gutter-xl">
            <a href="#" className="flex items-center gap-gutter-sm rounded">
              <span className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-primary text-light-on-primary">
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">auto_stories</span>
              </span>
              <span className="font-headline text-headline-sm text-light-on-surface">FolioMind</span>
            </a>
            <nav className="hidden md:flex items-center gap-gutter-xs">
              <button type="button" onClick={() => goToView('workspace')} className={`px-gutter-md py-gutter-xs rounded font-label text-label-lg ${view === 'workspace' ? 'bg-light-surface-container-low text-light-primary' : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'}`}>
                Workspace
              </button>
              <button type="button" onClick={() => goToView('documents')} className={`px-gutter-md py-gutter-xs rounded font-label text-label-lg ${view === 'documents' ? 'bg-light-surface-container-low text-light-primary' : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'}`}>
                My Documents
              </button>
              <button type="button" onClick={() => goToView('history')} className={`px-gutter-md py-gutter-xs rounded font-label text-label-lg ${view === 'history' ? 'bg-light-surface-container-low text-light-primary' : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'}`}>
                Chat History
              </button>
            </nav>
          </div>
          <div className="flex items-center gap-gutter-md">
            <button
              type="button"
              onClick={() => setUploadOpen(true)}
              className="shrink-0 inline-flex items-center justify-center gap-gutter-sm px-gutter-md sm:px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors"
            >
              <span className="material-symbols-outlined text-title-lg" aria-hidden="true">upload_file</span>
              <span className="font-label text-label-lg">Upload</span>
            </button>
          </div>
        </div>
        <div className="mt-gutter-md flex lg:hidden items-center gap-gutter-xs bg-light-surface-container-low p-gutter-xs rounded border border-light-outline-variant">
          <button
            type="button"
            onClick={showMobileSources}
            aria-pressed={sidebarOpen}
            className={mobileTabClass(sidebarOpen)}
          >
            Sources
          </button>
          <button
            type="button"
            onClick={showMobileViewer}
            aria-pressed={viewerTabActive}
            className={mobileTabClass(viewerTabActive)}
          >
            Viewer
          </button>
          <button
            type="button"
            onClick={showMobileChat}
            aria-pressed={panelOpen}
            className={mobileTabClass(panelOpen)}
          >
            Chat
          </button>
        </div>
      </header>

      {view === 'documents' ? (
        <DocumentsPage
          documents={documents}
          onOpenUpload={() => setUploadOpen(true)}
          onPreviewDocument={(doc, page) => handleOpenPreview(doc, page)}
          onOpenCitation={handleOpenCitation}
          onDeleteDocument={handleDeleteDocument}
          onSummarizeDocument={handleSummarize}
          summarizingId={summarizingId}
        />
      ) : view === 'history' ? (
        <ChatHistory
          chats={chats}
          onOpenChat={(chat) => {
            handleSelectChat(chat);
            goToView('workspace');
          }}
        />
      ) : (
      <main className="flex-1 grid grid-cols-1 lg:grid-cols-[260px_minmax(0,1fr)_400px] items-stretch min-h-0">
        <div className={`lg:block ${sidebarOpen ? 'block' : 'hidden'}`}>
          <Sidebar
            open={sidebarOpen}
            onClose={() => setSidebarOpen(false)}
            documents={documents}
            chats={chats}
            activeChatId={activeChatId}
            onNewChat={handleNewChat}
            onSelectChat={handleSelectChat}
            onDeleteChat={handleDeleteChat}
            onOpenUpload={() => setUploadOpen(true)}
            onPreviewDocument={(doc, page) => handleOpenPreview(doc, page)}
            onDeleteDocument={handleDeleteDocument}
            onSummarizeDocument={handleSummarize}
            summarizingId={summarizingId}
          />
        </div>

        <section className="flex flex-col bg-light-surface-container p-gutter-lg gap-gutter-lg min-h-0">
          {preview ? (
            <DocumentPreview
              inline
              documentId={preview.documentId}
              initialPage={preview.page}
              initialTab={preview.tab}
              onClose={closePreview}
              onSummarize={handleSummarize}
              onUseInChat={handleUseInChat}
              onAskQuestion={handleAskQuestion}
              summarizing={Boolean(summarizingId)}
            />
          ) : (
            <div className="flex-1 flex items-center justify-center rounded-md border border-dashed border-light-outline-variant bg-light-surface-container-low">
              <div className="text-center p-gutter-xl">
                <span className="material-symbols-outlined text-headline-lg text-light-primary" aria-hidden="true">picture_as_pdf</span>
                <p className="font-body text-body-md text-light-on-surface-variant mt-gutter-sm">
                  Select a document or citation to view it here.
                </p>
              </div>
            </div>
          )}
        </section>

        <div className={`${panelOpen ? 'block fixed inset-x-0 bottom-0 top-[var(--app-header-h)] z-40 bg-light-surface' : 'hidden'} lg:static lg:block lg:bg-transparent`}>
          <ChatWorkspace
            activeChat={activeChat}
            documents={documents}
            selectedDocIds={selectedDocIds}
            status={status}
            sending={sending}
            pending={pending}
            loadingChat={loadingChat}
            draft={draft}
            onDraftChange={setDraft}
            mode={mode}
            onModeChange={setMode}
            answerStyle={answerStyle}
            onStyleChange={setAnswerStyle}
            subject={subject}
            onSubjectChange={setSubject}
            onSend={handleSend}
            onOpenSidebar={() => setSidebarOpen(true)}
            onOpenAssistant={() => setPanelOpen(true)}
            onOpenUpload={() => setUploadOpen(true)}
            onOpenCitation={handleOpenCitation}
            onPickSuggestion={handlePickSuggestion}
            onScopeChange={handleScopeChange}
            onClose={() => setPanelOpen(false)}
            onNewChat={handleNewChat}
          />
        </div>
      </main>
      )}

      <UploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={handleUploaded}
        onPreview={(doc) => handleOpenPreview(doc, 1)}
        status={status}
      />

      <Toasts toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}