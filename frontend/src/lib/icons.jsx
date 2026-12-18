import React from 'react';

function createIcon(displayName, children) {
  function Icon({ size = 20, strokeWidth = 1.8, className = '', ...props }) {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeLinejoin="round"
        className={className ? `icon ${className}` : 'icon'}
        aria-hidden="true"
        focusable="false"
        {...props}
      >
        {children}
      </svg>
    );
  }
  Icon.displayName = displayName;
  return Icon;
}

export const AlertCircle = createIcon('AlertCircle', <><circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" /></>);
export const ArrowRight = createIcon('ArrowRight', <><line x1="5" y1="12" x2="19" y2="12" /><polyline points="12 5 19 12 12 19" /></>);
export const ArrowUpRight = createIcon('ArrowUpRight', <><line x1="7" y1="17" x2="17" y2="7" /><polyline points="7 7 17 7 17 17" /></>);
export const BarChart3 = createIcon('BarChart3', <><path d="M3 3v18h18" /><path d="M8 17v-5" /><path d="M13 17V8" /><path d="M18 17V5" /></>);
export const BookOpen = createIcon('BookOpen', <><path d="M2 4h6a4 4 0 0 1 4 4v12a3 3 0 0 0-3-3H2z" /><path d="M22 4h-6a4 4 0 0 0-4 4v12a3 3 0 0 1 3-3h7z" /></>);
export const BrainCircuit = createIcon('BrainCircuit', <><path d="M12 5a3 3 0 0 0-5.9-.7A3.5 3.5 0 0 0 4 10.5a3.5 3.5 0 0 0 1.5 5.9A3.2 3.2 0 0 0 12 19z" /><path d="M12 5a3 3 0 0 1 5.9-.7A3.5 3.5 0 0 1 20 10.5a3.5 3.5 0 0 1-1.5 5.9A3.2 3.2 0 0 1 12 19z" /><path d="M12 5v14" /><circle cx="9" cy="11" r="1" /><circle cx="15" cy="14" r="1" /><path d="M9 12v2.5" /><path d="M15 13v-2" /></>);
export const Check = createIcon('Check', <polyline points="20 6 9 17 4 12" />);
export const CheckCircle2 = createIcon('CheckCircle2', <><circle cx="12" cy="12" r="10" /><polyline points="8 12.5 11 15.5 16 9" /></>);
export const ChevronDown = createIcon('ChevronDown', <polyline points="6 9 12 15 18 9" />);
export const ChevronLeft = createIcon('ChevronLeft', <polyline points="15 18 9 12 15 6" />);
export const ChevronRight = createIcon('ChevronRight', <polyline points="9 18 15 12 9 6" />);
export const Eye = createIcon('Eye', <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>);
export const EyeOff = createIcon('EyeOff', <><path d="M10.7 5.1A10.4 10.4 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.2" /><path d="M6.6 6.6A17.5 17.5 0 0 0 2 12s3.5 7 10 7a9.7 9.7 0 0 0 5.4-1.6" /><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" /><line x1="3" y1="3" x2="21" y2="21" /></>);
export const FileText = createIcon('FileText', <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><polyline points="14 2 14 8 20 8" /><line x1="8" y1="13" x2="16" y2="13" /><line x1="8" y1="17" x2="14" y2="17" /></>);
export const GitCompare = createIcon('GitCompare', <><circle cx="6" cy="6" r="2.5" /><circle cx="18" cy="18" r="2.5" /><path d="M6 8.5V15a3 3 0 0 0 3 3h6.5" /><path d="M18 15.5V9a3 3 0 0 0-3-3H8.5" /><polyline points="10.5 3.5 8.5 6 10.5 8.5" /><polyline points="13.5 20.5 15.5 18 13.5 15.5" /></>);
export const Image = createIcon('Image', <><rect x="3" y="3" width="18" height="18" rx="3" /><circle cx="8.5" cy="8.5" r="1.6" /><path d="M21 15l-5-5L5 21" /></>);
export const ImageIcon = Image;
export const Info = createIcon('Info', <><circle cx="12" cy="12" r="10" /><line x1="12" y1="11" x2="12" y2="16" /><line x1="12" y1="8" x2="12.01" y2="8" /></>);
export const Layers = createIcon('Layers', <><polygon points="12 2 2 7 12 12 22 7 12 2" /><polyline points="2 12 12 17 22 12" /><polyline points="2 17 12 22 22 17" /></>);
export const Loader2 = createIcon('Loader2', <path d="M21 12a9 9 0 1 1-6.2-8.56" />);
export const Lock = createIcon('Lock', <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></>);
export const LogOut = createIcon('LogOut', <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><polyline points="16 17 21 12 16 7" /><line x1="21" y1="12" x2="9" y2="12" /></>);
export const Mail = createIcon('Mail', <><rect x="2" y="4" width="20" height="16" rx="2" /><polyline points="22 6 12 13 2 6" /></>);
export const Menu = createIcon('Menu', <><line x1="4" y1="7" x2="20" y2="7" /><line x1="4" y1="12" x2="20" y2="12" /><line x1="4" y1="17" x2="20" y2="17" /></>);
export const MessageSquare = createIcon('MessageSquare', <path d="M21 15a2 2 0 0 1-2 2H8l-5 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />);
export const MessageSquarePlus = createIcon('MessageSquarePlus', <><path d="M21 15a2 2 0 0 1-2 2H8l-5 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /><line x1="12" y1="8" x2="12" y2="14" /><line x1="9" y1="11" x2="15" y2="11" /></>);
export const PanelRightOpen = createIcon('PanelRightOpen', <><rect x="3" y="4" width="18" height="16" rx="2" /><line x1="15" y1="4" x2="15" y2="20" /><polyline points="11 10 8 12 11 14" /></>);
export const Paperclip = createIcon('Paperclip', <path d="M21.4 11.05l-9.19 9.19a5 5 0 0 1-7.07-7.07l9.19-9.19a3.5 3.5 0 0 1 4.95 4.95l-8.49 8.49a2 2 0 0 1-2.83-2.83l8.49-8.49" />);
export const Plus = createIcon('Plus', <><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></>);
export const ScanText = createIcon('ScanText', <><path d="M3 7V5a2 2 0 0 1 2-2h2" /><path d="M17 3h2a2 2 0 0 1 2 2v2" /><path d="M21 17v2a2 2 0 0 1-2 2h-2" /><path d="M7 21H5a2 2 0 0 1-2-2v-2" /><line x1="8" y1="9" x2="16" y2="9" /><line x1="7" y1="13" x2="17" y2="13" /><line x1="9" y1="17" x2="15" y2="17" /></>);
export const Send = createIcon('Send', <><line x1="22" y1="2" x2="11" y2="13" /><polygon points="22 2 15 22 11 13 2 9 22 2" /></>);
export const ShieldCheck = createIcon('ShieldCheck', <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><polyline points="8.5 12 11 14.5 15.5 9.5" /></>);
export const Sparkles = createIcon('Sparkles', <><path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9z" /><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z" /><path d="M5 2l.7 1.6 1.6.7-1.6.7L5 6.6l-.7-1.6-1.6-.7 1.6-.7z" /></>);
export const Table2 = createIcon('Table2', <><path d="M9 3H5a2 2 0 0 0-2 2v4h6z" /><path d="M15 3h4a2 2 0 0 1 2 2v4h-6z" /><path d="M3 15v4a2 2 0 0 0 2 2h4v-6z" /><path d="M15 15h6v4a2 2 0 0 1-2 2h-4z" /><line x1="3" y1="11" x2="21" y2="11" /><line x1="11" y1="3" x2="11" y2="21" /></>);
export const Trash2 = createIcon('Trash2', <><polyline points="3 6 5 6 21 6" /><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" /><path d="M10 11v6" /><path d="M14 11v6" /><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" /></>);
export const Upload = createIcon('Upload', <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="17 8 12 3 7 8" /><line x1="12" y1="3" x2="12" y2="15" /></>);
export const User = createIcon('User', <><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" /></>);
export const X = createIcon('X', <><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></>);
