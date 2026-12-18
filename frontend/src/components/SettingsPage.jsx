import { useState } from 'react';

export default function SettingsPage({ user, onLogout, onDeleteAccount }) {
  const [name, setName] = useState(user?.name || '');
  const [saved, setSaved] = useState(false);

  function handleSubmit(event) {
    event.preventDefault();
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  return (
    <main className="flex-1 w-full max-w-3xl mx-auto px-page-margin py-section flex flex-col gap-gutter-xl">
      <header className="flex flex-col gap-gutter-xs">
        <h1 className="font-headline text-headline-lg-mobile md:text-headline-lg text-light-on-surface">Settings</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          Manage your application preferences.
        </p>
      </header>

      <section aria-label="General settings" className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl flex flex-col gap-gutter-lg">
        <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-lg">
          <label className="flex flex-col gap-gutter-xs w-full">
            <span className="font-label text-label-md text-light-on-surface">Display name</span>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded bg-light-surface-container-low border border-light-outline-variant px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
            />
          </label>

          <div className="flex items-center justify-between gap-gutter-md pt-gutter-sm">
            <span className={`font-label text-label-md text-light-tertiary ${saved ? '' : 'hidden'}`}>Settings saved</span>
            <button type="submit" className="ml-auto inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors">
              <span className="font-label text-label-lg">Save changes</span>
            </button>
          </div>
        </form>
      </section>
    </main>
  );
}