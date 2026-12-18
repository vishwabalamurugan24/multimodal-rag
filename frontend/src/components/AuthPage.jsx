import { useState } from 'react';
import { Loader2, Mail, Lock, User, AlertCircle } from 'lucide-react';
import { api } from '../api.js';
import LogoMark from './Logo.jsx';

export default function AuthPage({ status, onAuth }) {
  const [mode, setMode] = useState('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [googleLoading, setGoogleLoading] = useState(false);

  const isLogin = mode === 'login';

  function switchMode(next) {
    setMode(next);
    setError('');
  }

  async function handleGoogleSignIn() {
    setGoogleLoading(true);
    setError('');
    try {
      const { url } = await api.googleLoginRedirect();
      window.location.href = url;
    } catch (err) {
      setError(err.message || 'Google sign-in is not available.');
    } finally {
      setGoogleLoading(false);
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    if (!isLogin && name.trim().length < 2) {
      setError('Enter your full name (at least 2 characters).');
      return;
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) {
      setError('Enter a valid email address.');
      return;
    }
    if (password.length < 8) {
      setError(isLogin ? 'Enter your password.' : 'Password must be at least 8 characters long.');
      return;
    }
    setSubmitting(true);
    try {
      const data = isLogin
        ? await api.login({ email: email.trim(), password })
        : await api.register({ name: name.trim(), email: email.trim(), password });
      onAuth(data);
    } catch (err) {
      setError(err.message || 'Something went wrong. Try again.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="min-h-screen flex flex-col items-center justify-center px-page-margin py-section bg-light-surface">
      <div className="w-full max-w-md flex flex-col gap-gutter-xl">
        <header className="flex flex-col items-center text-center gap-gutter-sm">
          <span className="inline-flex items-center justify-center w-11 h-11 rounded-md bg-light-primary text-light-on-primary">
            <span className="material-symbols-outlined text-headline-md" aria-hidden="true">auto_stories</span>
          </span>
          <h1 className="font-headline text-headline-md text-light-on-surface">
            {isLogin ? 'Sign in to FolioMind' : 'Create your FolioMind account'}
          </h1>
          <p className="font-body text-body-md text-light-on-surface-variant">
            Analyze PDFs, scanned charts, and documents with source-verified RAG.
          </p>
        </header>

        <section className="rounded-md bg-light-surface-container-lowest border border-light-outline-variant p-gutter-xl shadow-sm flex flex-col gap-gutter-lg">
          <button
            type="button"
            onClick={handleGoogleSignIn}
            disabled={googleLoading}
            className="w-full inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-surface-container-lowest text-light-on-surface border border-light-outline-variant hover:bg-light-surface-container-low transition-colors disabled:opacity-60"
          >
            {googleLoading && <Loader2 size={18} className="animate-spin text-light-primary" />}
            <span className="material-symbols-outlined text-title-lg text-light-primary" aria-hidden="true">account_circle</span>
            <span className="font-label text-label-lg">Continue with Google</span>
          </button>

          <div className="flex items-center gap-gutter-md">
            <span className="flex-1 h-px bg-light-outline-variant" />
            <span className="font-label text-label-md text-light-on-surface-variant">or</span>
            <span className="flex-1 h-px bg-light-outline-variant" />
          </div>

          <div className="grid grid-cols-2 gap-gutter-xs bg-light-surface-container-low p-gutter-xs rounded border border-light-outline-variant">
            <button
              type="button"
              onClick={() => switchMode('login')}
              className={`py-gutter-xs px-gutter-sm rounded-sm font-label text-label-md ${
                isLogin
                  ? 'bg-light-surface-container-lowest text-light-primary'
                  : 'text-light-on-surface-variant hover:text-light-on-surface'
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => switchMode('register')}
              className={`py-gutter-xs px-gutter-sm rounded-sm font-label text-label-md ${
                !isLogin
                  ? 'bg-light-surface-container-lowest text-light-primary'
                  : 'text-light-on-surface-variant hover:text-light-on-surface'
              }`}
            >
              Create account
            </button>
          </div>

          {error && (
            <div className="flex items-start gap-gutter-xs p-gutter-sm rounded bg-light-error-container text-light-on-error-container font-body text-body-sm">
              <AlertCircle size={16} />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
            {!isLogin && (
              <label className="flex flex-col gap-gutter-xs w-full">
                <span className="font-label text-label-md text-light-on-surface">Full name</span>
                <div className="relative flex items-center">
                  <span className="material-symbols-outlined absolute left-3 text-title-lg text-light-on-surface-variant pointer-events-none" aria-hidden="true">person</span>
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Your name"
                    className="w-full rounded bg-light-surface-container-low border border-light-outline-variant pl-10 pr-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
                  />
                </div>
              </label>
            )}

            <label className="flex flex-col gap-gutter-xs w-full">
              <span className="font-label text-label-md text-light-on-surface">Email address</span>
              <div className="relative flex items-center">
                <span className="material-symbols-outlined absolute left-3 text-title-lg text-light-on-surface-variant pointer-events-none" aria-hidden="true">mail</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@researchlab.org"
                  className="w-full rounded bg-light-surface-container-low border border-light-outline-variant pl-10 pr-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
                />
              </div>
            </label>

            <label className="flex flex-col gap-gutter-xs w-full">
              <span className="font-label text-label-md text-light-on-surface">Password</span>
              <div className="relative flex items-center">
                <span className="material-symbols-outlined absolute left-3 text-title-lg text-light-on-surface-variant pointer-events-none" aria-hidden="true">lock</span>
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full rounded bg-light-surface-container-low border border-light-outline-variant pl-10 pr-10 py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant focus:border-light-secondary focus:ring-1 focus:ring-light-secondary"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 text-light-on-surface-variant hover:text-light-on-surface"
                  aria-label="Toggle password visibility"
                >
                  <span className="material-symbols-outlined text-title-lg" aria-hidden="true">{showPassword ? 'visibility_off' : 'visibility'}</span>
                </button>
              </div>
            </label>

            <button
              type="submit"
              disabled={submitting}
              className="w-full inline-flex items-center justify-center gap-gutter-sm px-gutter-lg py-gutter-sm rounded bg-light-primary text-light-on-primary hover:bg-light-primary-container transition-colors disabled:opacity-60"
            >
              {submitting && <Loader2 size={18} className="animate-spin" />}
              <span className="font-label text-label-lg">{isLogin ? 'Sign in with email' : 'Create account'}</span>
            </button>
          </form>

          <p className="text-center font-body text-body-sm text-light-on-surface-variant">
            Protected by email &amp; password authentication.
          </p>
        </section>
      </div>
    </main>
  );
}