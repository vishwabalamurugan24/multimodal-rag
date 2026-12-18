import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

const ICONS = {
  success: CheckCircle2,
  error: AlertCircle,
  info: Info,
};

const STYLES = {
  success: 'bg-light-tertiary-container text-light-on-tertiary-container border-light-tertiary',
  error: 'bg-light-error-container text-light-on-error-container border-light-error',
  info: 'bg-light-surface-container-lowest text-light-on-surface border-light-outline-variant',
};

export default function Toasts({ toasts, onDismiss }) {
  return (
    <div className="fixed bottom-gutter-lg right-gutter-lg z-[60] flex flex-col gap-gutter-sm" aria-live="polite" aria-atomic="false">
      {toasts.map((toast) => {
        const Icon = ICONS[toast.type] || Info;
        return (
          <div
            key={toast.id}
            role="status"
            className={`flex items-center gap-gutter-sm rounded-md border px-gutter-md py-gutter-sm shadow-lg ${STYLES[toast.type] || STYLES.info}`}
          >
            <Icon size={18} />
            <p className="font-body text-body-sm">{toast.message}</p>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label="Dismiss notification"
              className="inline-flex items-center justify-center w-6 h-6 rounded hover:opacity-80"
            >
              <X size={15} />
            </button>
          </div>
        );
      })}
    </div>
  );
}