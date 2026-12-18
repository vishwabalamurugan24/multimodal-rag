import { useCallback, useEffect, useRef, useState } from 'react';
import { Loader2 } from 'lucide-react';
import {
  api,
  clearSession,
  getStoredUser,
  getToken,
  setSession,
  updateStoredUser,
} from './api.js';
import AuthPage from './components/AuthPage.jsx';
import LandingPage from './components/LandingPage.jsx';
import ChatWorkspace from './components/ChatWorkspace.jsx';
import ChatHistory from './components/ChatHistory.jsx';
import DocumentsPage from './components/DocumentsPage.jsx';
import SettingsPage from './components/SettingsPage.jsx';
import DocumentPreview from './components/DocumentPreview.jsx';
import Sidebar from './components/Sidebar.jsx';
import Toasts from './components/Toasts.jsx';
import UploadModal from './components/UploadModal.jsx';
import { truncate } from './utils.js';
import GoogleCallbackPage from './components/GoogleCallbackPage.jsx';

const TAB_BY_CHUNK_TYPE = {
  table: 'tables',
  chart: 'visuals',
  diagram: 'visuals',
  image: 'visuals',
  photo: 'visuals',
};

function BootScreen() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center gap-gutter-md bg-light-surface">
      <div className="inline-flex items-center justify-center w-12 h-12 rounded bg-light-primary text-light-on-primary">
        <span className="material-symbols-outlined text-headline-sm" aria-hidden="true">auto_stories</span>
      </div>
      <div className="flex flex-col items-center gap-gutter-xs">
        <strong className="font-headline text-headline-sm text-light-on-surface">FolioMind</strong>
        <span className="font-body text-body-sm text-light-on-surface-variant">Preparing your workspace…</span>
      </div>
      <Loader2 size={20} className="animate-spin text-light-primary" />
    </div>
  );
}

export default function App() {
  const [token, setToken] = useState(() => getToken());
  const [showAuth, setShowAuth] = useState(false);
  const [user, setUser] = useState(() => getStoredUser());
  const [authChecking, setAuthChecking] = useState(() => Boolean(getToken()));
  const [status, setStatus] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [chats, setChats] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [activeChat, setActiveChat] = useState(null);
  const [selectedDocIds, setSelectedDocIds] = useState([]);
  const [loadingChat, setLoadingChat] = useState(false);
  const [draft, setDraft] = useState('');
  const [mode, setMode] = useState('qa');
  const [sending, setSending] = useState(false);
  const [pending, setPending] = useState(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [summarizingId, setSummarizingId] = useState(null);
  const [view, setView] = useState('workspace');
  const [toasts, setToasts] = useState([]);
  const toastSeq = useRef(0);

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

  const logout = useCallback(() => {
    clearSession();
    setToken(null);
    setUser(null);
    setAuthChecking(false);
    setDocuments([]);
    setChats([]);
    setActiveChatId(null);
    setActiveChat(null);
    setSelectedDocIds([]);
    setDraft('');
    setMode('qa');
    setSending(false);
    setPending(null);
    setUploadOpen(false);
    setPreview(null);
    setSidebarOpen(false);
    setPanelOpen(false);
    setSummarizingId(null);
    setShowAuth(false);
  }, []);

  useEffect(() => {
    function onUnauthorized() {
      if (getToken()) {
        logout();
        addToast('Your session expired. Please sign in again.', 'error');
      }
    }
    window.addEventListener('lumina:unauthorized', onUnauthorized);
    return () => window.removeEventListener('lumina:unauthorized', onUnauthorized);
  }, [logout, addToast]);

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const me = await api.me();
        if (cancelled) return;
        setUser(me);
        updateStoredUser(me);

        const [docs, chatList] = await Promise.all([api.listDocuments(), api.listChats()]);
        if (cancelled) return;
        setDocuments(docs);
        setChats(chatList);

        if (chatList.length > 0) {
          const first = chatList[0];
          setActiveChatId(first.id);
          const readyIds = new Set(docs.filter((doc) => doc.status === 'ready').map((doc) => doc.id));
          setSelectedDocIds((first.document_ids || []).filter((id) => readyIds.has(id)));
          try {
            const detail = await api.getChat(first.id);
            if (!cancelled) {
              setActiveChat(detail);
              setSelectedDocIds((detail.document_ids || []).filter((id) => readyIds.has(id)));
            }
          } catch {
            /* Keep the first chat selected in the sidebar; clicking retries loading. */
          }
        }
      } catch (error) {
        if (error?.status === 401) {
          logout();
        } else if (!cancelled) {
          addToast(error?.message || 'Could not load your workspace. Check that the backend is running.', 'error');
        }
      } finally {
        if (!cancelled) setAuthChecking(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token, logout, addToast]);

  function handleAuth(data) {
    setSession(data.access_token, data.user);
    setAuthChecking(true);
    setUser(data.user);
    setToken(data.access_token);
    refreshStatus();
  }

  function upsertChat(chat) {
    setChats((previous) => [chat, ...previous.filter((item) => item.id !== chat.id)]);
  }

  function handleNewChat() {
    setActiveChatId(null);
    setActiveChat(null);
    setSelectedDocIds([]);
    setDraft('');
    setMode('qa');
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
      if (error?.status !== 401) addToast(error.message || 'Could not update the chat scope.', 'error');
    }
  }

  async function handleSend() {
    const content = draft.trim();
    if (!content || sending) return;
    const chosenMode = mode;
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
        document_ids: scopeAtSend,
      });

      setActiveChat((previous) => {
        const base = created ? [] : previous?.id === response.chat.id ? previous.messages : [];
        return { ...response.chat, messages: [...base, response.user_message, response.assistant_message] };
      });
      setChats((previous) => [response.chat, ...previous.filter((item) => item.id !== response.chat.id)]);
      refreshStatus();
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

  function handleOpenPreview(doc, page = 1, tab = 'extracted') {
    setPreview({ documentId: doc.id, page: page || 1, tab, stamp: Date.now() });
    setSidebarOpen(false);
  }

  function handleOpenCitation(citation) {
    setPreview({
      documentId: citation.document_id,
      page: citation.page_number || 1,
      tab: TAB_BY_CHUNK_TYPE[citation.chunk_type] || 'extracted',
      stamp: Date.now(),
    });
    setPanelOpen(false);
  }

  function handleUseInChat(detail) {
    handleScopeChange([detail.id]);
    setPreview(null);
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
      if (preview?.documentId === doc.id) setPreview(null);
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
    setPreview(null);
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

  if (authChecking) return <BootScreen />;

  // Show the Google callback page if we're returning from Google OAuth
  if (window.location.pathname === '/auth/google/callback') {
    return (
      <>
        <GoogleCallbackPage />
        <Toasts toasts={toasts} onDismiss={dismissToast} />
      </>
    );
  }

  if (!token || !user) {
    if (!showAuth) {
      return (
        <>
          <LandingPage onGetStarted={() => setShowAuth(true)} onSignIn={() => setShowAuth(true)} />
          <Toasts toasts={toasts} onDismiss={dismissToast} />
        </>
      );
    }
    return (
      <>
        <AuthPage status={status} onAuth={handleAuth} />
        <Toasts toasts={toasts} onDismiss={dismissToast} />
      </>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-light-surface text-light-on-surface font-body">
      <header className="sticky top-0 z-30 bg-light-surface-container-lowest border-b border-light-outline-variant px-page-margin py-gutter-md">
        <div className="flex items-center justify-between gap-gutter-lg">
          <div className="flex items-center gap-gutter-xl">
            <a href="#" className="flex items-center gap-gutter-sm rounded">
              <span className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-primary text-light-on-primary">
                <span className="material-symbols-outlined text-title-lg" aria-hidden="true">auto_stories</span>
              </span>
              <span className="font-headline text-headline-sm text-light-on-surface">FolioMind</span>
            </a>
            <nav className="hidden md:flex items-center gap-gutter-xs">
              <button type="button" onClick={() => setView('workspace')} className={`px-gutter-md py-gutter-xs rounded font-label text-label-lg ${view === 'workspace' ? 'bg-light-surface-container-low text-light-primary' : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'}`}>
                Workspace
              </button>
              <button type="button" onClick={() => setView('documents')} className={`px-gutter-md py-gutter-xs rounded font-label text-label-lg ${view === 'documents' ? 'bg-light-surface-container-low text-light-primary' : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'}`}>
                My Documents
              </button>
              <button type="button" onClick={() => setView('history')} className={`px-gutter-md py-gutter-xs rounded font-label text-label-lg ${view === 'history' ? 'bg-light-surface-container-low text-light-primary' : 'text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface'}`}>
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
            <button type="button" onClick={() => setView('settings')} className="inline-flex items-center gap-gutter-sm px-gutter-sm py-gutter-xs rounded-full border border-light-outline-variant bg-light-surface-container-low hover:bg-light-surface-container transition-colors">
              <span className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-light-primary-container text-light-on-primary font-label text-label-md">
                {user?.name?.slice(0, 2)?.toUpperCase() || 'AR'}
              </span>
              <span className="hidden sm:inline font-label text-label-md text-light-on-surface pr-gutter-xs">{user?.name || 'User'}</span>
            </button>
          </div>
        </div>
        <div className="mt-gutter-md flex md:hidden items-center gap-gutter-xs bg-light-surface-container-low p-gutter-xs rounded border border-light-outline-variant">
          <button type="button" onClick={() => setSidebarOpen(true)} className="flex-1 py-gutter-xs px-gutter-sm rounded text-center font-label text-label-md text-light-on-surface-variant">
            Sources
          </button>
          <button type="button" className="flex-1 py-gutter-xs px-gutter-sm rounded text-center font-label text-label-md bg-light-surface-container-lowest text-light-primary">
            Viewer
          </button>
          <button type="button" onClick={() => setPanelOpen(true)} className="flex-1 py-gutter-xs px-gutter-sm rounded text-center font-label text-label-md text-light-on-surface-variant">
            Chat
          </button>
        </div>
      </header>

      {view === 'documents' ? (
        <DocumentsPage
          documents={documents}
          onOpenUpload={() => setUploadOpen(true)}
          onPreviewDocument={(doc, page) => handleOpenPreview(doc, page)}
          onDeleteDocument={handleDeleteDocument}
          onSummarizeDocument={handleSummarize}
          summarizingId={summarizingId}
        />
      ) : view === 'settings' ? (
        <SettingsPage user={user} onLogout={logout} onDeleteAccount={async () => { await api.deleteAccount(); logout(); }} />
      ) : view === 'history' ? (
        <ChatHistory
          chats={chats}
          onOpenChat={(chat) => {
            handleSelectChat(chat);
            setView('workspace');
          }}
        />
      ) : (
      <main className="flex-1 grid grid-cols-1 lg:grid-cols-[260px_minmax(0,1fr)_400px] items-stretch min-h-0">
        <div className={`lg:block ${sidebarOpen ? 'block' : 'hidden'}`}>
          <Sidebar
            open={sidebarOpen}
            onClose={() => setSidebarOpen(false)}
            user={user}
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
            onLogout={logout}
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
              onClose={() => setPreview(null)}
              onSummarize={handleSummarize}
              onUseInChat={handleUseInChat}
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

        <div className={`${panelOpen ? 'block fixed inset-0 z-40 bg-light-surface' : 'hidden'} lg:static lg:block lg:bg-transparent`}>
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