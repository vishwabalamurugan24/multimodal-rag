import { useState } from 'react';
import { LogOut, Trash2 } from 'lucide-react';

export default function SettingsPage({ user, onLogout, onDeleteAccount }) {
  const [name, setName] = useState(user?.name || '');
  const [saved, setSaved] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');

  async function handleDelete() {
    if (!window.confirm('Delete your account permanently? This cannot be undone.')) return;
    setDeleting(true);
    setDeleteError('');
    try {
      await onDeleteAccount();
    } catch (err) {
      setDeleteError(err?.message || 'Could not delete the account.');
      setDeleting(false);
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  const initials = (user?.name || 'AR').slice(0, 2).toUpperCase();

  return (
    <main className="flex-1 w-full max-w-3xl mx-auto px-page-margin py-section flex flex-col gap-gutter-xl">
      <header className="flex flex-col gap-gutter-xs">
        <h1 className="font-headline text-headline-lg-mobile md:text-headline-lg text-light-on-surface">Profile &amp; Settings</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          Manage your account identity, session, and stored document index.
        </p>
      </header>

      <section aria-label="Account profile" className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl flex flex-col gap-gutter-lg">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-lg pb-gutter-lg border-b border-light-outline-variant">
          <div className="flex items-center gap-gutter-lg">
            <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-light-primary-container text-light-on-primary font-headline text-headline-md">
              {initials}
            </div>
            <div className="flex flex-col gap-gutter-xs">
              <h2 className="font-headline text-headline-sm text-light-on-surface">{user?.name || 'User'}</h2>
              <p className="font-body text-body-md text-light-on-surface-variant">{user?.email || ''}</p>
            </div>
          </div>
          <button type="button" className="self-start sm:self-auto px-gutter-md py-gutter-sm rounded border border-light-outline-variant bg-light-surface-container-low hover:bg-light-surface-container font-label text-label-md text-light-on-surface transition-colors">
            Change photo
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-lg">
          <label className="flex flex-col gap-gutter-xs w-full">
            <span className="font-label text-label-md text-light-on-surface">Full name</span>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded bg-light-surface-container-low border border-light-outline-variant px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
            />
          </label>

          <label className="flex flex-col gap-gutter-xs w-full">
            <span className="font-label text-label-md text-light-on-surface">Email address</span>
            <input
              type="email"
              value={user?.email || ''}
              disabled
              className="w-full rounded bg-light-surface-container border border-light-outline-variant px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface-variant cursor-not-allowed"
            />
          </label>

          <div className="flex items-center justify-between gap-gutter-md pt-gutter-sm">
            <span className={`font-label text-label-md text-light-tertiary ${saved ? '' : 'hidden'}`}>Profile updated</span>
            <button type="submit" className="ml-auto inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors">
              <span className="font-label text-label-lg">Save changes</span>
            </button>
          </div>
        </form>
      </section>

      <section aria-label="Session management" className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-md">
        <div className="flex flex-col gap-gutter-xs">
          <h2 className="font-title text-title-lg text-light-on-surface">Active session</h2>
          <p className="font-body text-body-md text-light-on-surface-variant">Signed in via email &amp; password</p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="self-start sm:self-auto inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-surface-container-lowest text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container-low transition-colors"
        >
          <LogOut size={18} />
          <span className="font-label text-label-lg">Log out</span>
        </button>
      </section>

      <section aria-label="Danger zone" className="rounded-md bg-light-error-container border border-light-error p-gutter-xl flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-md">
        <div className="flex flex-col gap-gutter-xs">
          <h2 className="font-title text-title-lg text-light-on-error-container">Delete account</h2>
          <p className="font-body text-body-md text-light-on-error-container text-pretty">
            Permanently remove your profile, uploaded documents, and chat history.
          </p>
        </div>
        <button
          type="button"
          onClick={handleDelete}
          disabled={deleting}
          className="shrink-0 self-start sm:self-auto inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-error text-light-on-error hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <Trash2 size={18} />
          <span className="font-label text-label-lg">{deleting ? 'Deleting...' : 'Delete account'}</span>
        </button>
        {deleteError && <p className="font-body text-body-sm text-light-error">{deleteError}</p>}
      </section>
    </main>
  );
}