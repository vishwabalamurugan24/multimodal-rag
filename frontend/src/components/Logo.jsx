import { useId } from 'react';

export default function LogoMark({ size = 38, className = '' }) {
  const gradientId = useId().replace(/:/g, '');
  return (
    <span className={`inline-grid place-items-center shrink-0 leading-none ${className}`} style={{ width: size, height: size }} aria-hidden="true">
      <svg viewBox="0 0 48 48" width={size} height={size} role="presentation">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#8170ff" />
            <stop offset="55%" stopColor="#5f58ee" />
            <stop offset="100%" stopColor="#19c4a4" />
          </linearGradient>
        </defs>
        <rect width="48" height="48" rx="14" fill={`url(#${gradientId})`} />
        <path d="M15 12.5h12.6l5.9 5.9V35a2 2 0 0 1-2 2H15a2 2 0 0 1-2-2V14.5a2 2 0 0 1 2-2Z" fill="rgba(255,255,255,.95)" />
        <path d="M27.6 12.5v5.9h5.9" fill="rgba(12,18,34,.18)" />
        <path d="M17.8 24.2h11.6M17.8 28.6h8.2" stroke="#5647e8" strokeWidth="2.1" strokeLinecap="round" />
        <circle cx="35" cy="12.5" r="5" fill="#0c1222" stroke="#fff" strokeWidth="1.5" />
        <path d="M35 9.6l.85 2.05 2.05.85-2.05.85L35 15.4l-.85-2.05-2.05-.85 2.05-.85L35 9.6Z" fill="#fff" />
      </svg>
    </span>
  );
}
