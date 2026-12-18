import { useEffect, useState } from 'react';
import { Loader2, AlertCircle } from 'lucide-react';
import { api, setSession } from '../api.js';

export default function GoogleCallbackPage() {
  const [status, setStatus] = useState('loading');
  const [error, setError] = useState('');

  useEffect(() => {
    const code = new URLSearchParams(window.location.search).get('code');
    const errorParam = new URLSearchParams(window.location.search).get('error');

    if (errorParam) {
      setError(`Google sign-in was cancelled.`);
      setStatus('error');
      return;
    }

    if (!code) {
      setError('No authorization code was provided.');
      setStatus('error');
      return;
    }

    let cancelled = false;

    (async () => {
      try {
        const data = await api.googleCallback(code);
        if (cancelled) return;

        // Store the token and user, then redirect to the app
        setSession(data.access_token, data.user);
        window.location.href = '/';
      } catch (err) {
        if (cancelled) return;
        setError(err.message || 'Sign-in failed. Try again.');
        setStatus('error');
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  if (status === 'error') {
    return (
      <main className="min-h-screen flex flex-col items-center justify-center px-page-margin py-section bg-light-surface">
        <div className="w-full max-w-md flex flex-col gap-gutter-xl">
          <div className="flex flex-col items-center text-center gap-gutter-sm">
            <span className="inline-flex items-center justify-center w-12 h-12 rounded-full bg-light-error text-light-on-error">
              <AlertCircle size={24} />
            </span>
            <h1 className="font-headline text-headline-md text-light-on-surface">Sign-in Error</h1>
          </div>
          <div className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl">
            <p className="font-body text-body-md text-light-on-error">{error}</p>
            <a
              href="/"
              className="mt-gutter-lg inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors"
            >
              Return to sign in
            </a>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen flex flex-col items-center justify-center px-page-margin py-section bg-light-surface">
      <div className="flex flex-col items-center gap-gutter-md">
        <Loader2 size={32} className="animate-spin text-light-primary" />
        <p className="font-body text-body-md text-light-on-surface-variant">Signing in with Google…</p>
      </div>
    </main>
  );
}
