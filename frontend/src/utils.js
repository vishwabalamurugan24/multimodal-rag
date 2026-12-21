import {
  Sparkles,
  FileText,
  Image as ImageIcon,
  Table2,
  BarChart3,
  GitCompare,
  ScanText,
  BookOpen,
  Layers,
} from 'lucide-react';

export const MODES = [
  {
    id: 'qa',
    label: 'Answer',
    icon: Sparkles,
    placeholder: 'Ask anything about your documents…',
    helper: 'Grounded question answering',
  },
  {
    id: 'summarize',
    label: 'Summarize',
    icon: FileText,
    placeholder: 'Summarize the selected documents…',
    helper: 'Structured summary with key data',
  },
  {
    id: 'explain_image',
    label: 'Explain visual',
    icon: ImageIcon,
    placeholder: 'Explain the diagram or image in the selected documents…',
    helper: 'Image, diagram and figure explanation',
  },
  {
    id: 'analyze_table',
    label: 'Analyze table',
    icon: Table2,
    placeholder: 'Analyze the table and highlight important values…',
    helper: 'Table analysis and comparison',
  },
  {
    id: 'interpret_chart',
    label: 'Read chart',
    icon: BarChart3,
    placeholder: 'Interpret the chart: trends, values and outliers…',
    helper: 'Chart and graph interpretation',
  },
  {
    id: 'compare',
    label: 'Compare',
    icon: GitCompare,
    placeholder: 'Compare the selected documents…',
    helper: 'Side-by-side document comparison',
  },
  {
    id: 'explain',
    label: 'Explain',
    icon: BookOpen,
    placeholder: 'Paste a maths sum or ask to explain a topic from your documents…',
    helper: 'Step-by-step explanation for maths and other subjects',
  },
];

export const MODE_MAP = Object.fromEntries(MODES.map((mode) => [mode.id, mode]));

export const SUBJECTS = [
  { id: 'general', label: 'Any subject' },
  { id: 'mathematics', label: 'Maths' },
  { id: 'physics', label: 'Physics' },
  { id: 'chemistry', label: 'Chemistry' },
  { id: 'biology', label: 'Biology' },
  { id: 'computer_science', label: 'Computer Science' },
  { id: 'history', label: 'History' },
  { id: 'geography', label: 'Geography' },
  { id: 'economics', label: 'Economics' },
  { id: 'english', label: 'English' },
];

export const STYLES = [
  { id: 'default', label: 'Normal' },
  { id: 'short', label: 'Short' },
  { id: 'simple', label: 'Simple words' },
  { id: 'detailed', label: 'Detailed' },
];

export const SUGGESTIONS = [
  {
    mode: 'qa',
    title: 'Ask a question',
    prompt: 'What are the key findings in these documents?',
    accent: 'violet',
  },
  {
    mode: 'summarize',
    title: 'Summarize a report',
    prompt: 'Summarize the selected documents in a structured way.',
    accent: 'mint',
  },
  {
    mode: 'interpret_chart',
    title: 'Read a chart',
    prompt: 'Interpret the main chart: trends, key values and comparisons.',
    accent: 'amber',
  },
  {
    mode: 'compare',
    title: 'Compare documents',
    prompt: 'Compare the selected documents and highlight key similarities and differences.',
    accent: 'blue',
  },
  {
    mode: 'explain',
    title: 'Explain a topic',
    prompt: 'Explain the main formula or method in these documents step by step.',
    accent: 'violet',
  },
];

export const CHUNK_META = {
  text: { label: 'Text', icon: FileText },
  ocr: { label: 'OCR', icon: ScanText },
  table: { label: 'Table', icon: Table2 },
  chart: { label: 'Chart', icon: BarChart3 },
  diagram: { label: 'Diagram', icon: Layers },
  image: { label: 'Visual', icon: ImageIcon },
  docling: { label: 'Docling', icon: BookOpen },
};

export function chunkMeta(type) {
  return CHUNK_META[type] || { label: type || 'Source', icon: FileText };
}

export function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 KB';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(bytes < 10240 ? 1 : 0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function timeAgo(iso) {
  if (!iso) return '';
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return '';
  const seconds = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (seconds < 45) return 'just now';
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  if (seconds < 86400 * 7) return `${Math.floor(seconds / 86400)}d ago`;
  return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export function formatTime(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
}

export function initials(name = '') {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return 'U';
  return (parts[0][0] + (parts[1]?.[0] || '')).toUpperCase();
}

export function fileKind(filename = '', fileType = '') {
  const type = (fileType || filename.split('.').pop() || '').toLowerCase();
  if (type === 'pdf') return 'pdf';
  if (['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tiff', 'tif', 'image'].includes(type)) return 'image';
  return 'text';
}

export function scopeLabel(documents, selectedIds) {
  if (!selectedIds || selectedIds.length === 0) return 'All documents';
  const names = selectedIds
    .map((id) => documents.find((doc) => doc.id === id)?.filename)
    .filter(Boolean);
  if (!names.length) return 'All documents';
  if (names.length === 1) return names[0];
  return `${names.length} documents`;
}

export function truncate(text = '', max = 48) {
  if (text.length <= max) return text;
  return `${text.slice(0, max - 1).trimEnd()}…`;
}
