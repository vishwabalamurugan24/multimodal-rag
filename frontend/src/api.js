function resolveApiBase() {
  const configured = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');
  if (!configured) return '/api';
  try {
    const url = new URL(configured);
    if (url.pathname === '' || url.pathname === '/') return `${url.origin}/api`;
  } catch {
    /* Keep the configured value as-is. */
  }
  return configured;
}

const BASE = resolveApiBase();

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

function pickDetail(data, fallback) {
  if (!data) return fallback;
  const detail = data.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg || 'Invalid value').join(' ');
  }
  if (detail && typeof detail === 'object') return detail.message || fallback;
  return fallback;
}

async function request(path, { method = 'GET', body, signal } = {}) {
  const headers = { Accept: 'application/json' };
  let payload;
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(`${BASE}${path}`, { method, headers, body: payload, signal });
  } catch (error) {
    if (error?.name === 'AbortError') throw error;
    throw new ApiError('Cannot reach the backend. Please try again.', 0);
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    throw new ApiError(pickDetail(data, `Request failed (HTTP ${response.status}).`), response.status);
  }
  return data;
}

export const api = {
  status: () => request('/system/status'),
  listDocuments: () => request('/documents'),
  getDocument: (id) => request(`/documents/${id}`),
  getDocumentQuestions: (id) => request(`/documents/${id}/questions`),
  getDocumentInsights: (id) => request(`/documents/${id}/insights`),
  search: (query, limit = 8) => request('/documents/search', { method: 'POST', body: { query, limit } }),
  deleteDocument: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
  summarizeDocument: (id) => request(`/documents/${id}/summary`, { method: 'POST' }),
  listChats: () => request('/chats'),
  createChat: (body = {}) => request('/chats', { method: 'POST', body }),
  getChat: (id) => request(`/chats/${id}`),
  updateChat: (id, body) => request(`/chats/${id}`, { method: 'PATCH', body }),
  deleteChat: (id) => request(`/chats/${id}`, { method: 'DELETE' }),
  sendMessage: (chatId, body) => request(`/chats/${chatId}/messages`, { method: 'POST', body }),
  getFollowUps: (chatId, messageId) =>
    request(`/chats/${chatId}/messages/${messageId}/follow-ups`),
};

export async function fetchDocumentPreview(documentId, page = 1) {
  let response;
  try {
    response = await fetch(`${BASE}/documents/${documentId}/preview?page=${page}`);
  } catch {
    throw new ApiError('Could not load the document preview.', 0);
  }
  if (!response.ok) {
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    throw new ApiError(pickDetail(data, 'No preview is available for this page.'), response.status);
  }
  return response.blob();
}

export function uploadDocument(file, { onProgress } = {}) {
  // Upload the file directly to the backend as multipart form data.
  const form = new FormData()
  form.append('file', file, file.name)

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${BASE}/documents/upload`)
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    }
    xhr.onerror = () => {
      reject(new ApiError('Cannot reach the backend. Please try again.', 0))
    }
    xhr.onload = () => {
      let data = null
      try {
        data = JSON.parse(xhr.responseText)
      } catch {
        data = null
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress?.(100)
        resolve(data)
        return
      }
      reject(new ApiError(pickDetail(data, `Upload failed (HTTP ${xhr.status}).`), xhr.status))
    }
    xhr.send(form)
  })
}
