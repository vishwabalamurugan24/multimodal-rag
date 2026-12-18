const TOKEN_KEY = 'lumina_token';
const USER_KEY = 'lumina_user';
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

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setSession(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function updateStoredUser(user) {
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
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

async function request(path, { method = 'GET', body, auth = true, signal } = {}) {
  const headers = { Accept: 'application/json' };
  const token = getToken();
  if (auth && token) headers.Authorization = `Bearer ${token}`;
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
    throw new ApiError('Cannot reach the backend. Make sure the FastAPI server is running on port 8000.', 0);
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    if (response.status === 401 && auth && !path.startsWith('/auth/')) {
      window.dispatchEvent(new CustomEvent('lumina:unauthorized'));
    }
    throw new ApiError(pickDetail(data, `Request failed (HTTP ${response.status}).`), response.status);
  }
  return data;
}

export const api = {
  register: (body) => request('/auth/register', { method: 'POST', body, auth: false }),
  login: (body) => request('/auth/login', { method: 'POST', body, auth: false }),
  googleLoginRedirect: () => request('/auth/google/login', { method: 'GET', auth: false }),
  me: () => request('/auth/me'),
  deleteAccount: () => request('/auth/me', { method: 'DELETE' }),
  googleCallback: (code) => request('/auth/google/callback?code=' + encodeURIComponent(code), { method: 'GET', auth: false }),
  status: () => request('/system/status', { auth: false }),
  listDocuments: () => request('/documents'),
  getDocument: (id) => request(`/documents/${id}`),
  deleteDocument: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
  summarizeDocument: (id) => request(`/documents/${id}/summary`, { method: 'POST' }),
  listChats: () => request('/chats'),
  createChat: (body = {}) => request('/chats', { method: 'POST', body }),
  getChat: (id) => request(`/chats/${id}`),
  updateChat: (id, body) => request(`/chats/${id}`, { method: 'PATCH', body }),
  deleteChat: (id) => request(`/chats/${id}`, { method: 'DELETE' }),
  sendMessage: (chatId, body) => request(`/chats/${chatId}/messages`, { method: 'POST', body }),
};

export async function fetchDocumentPreview(documentId, page = 1) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response;
  try {
    response = await fetch(`${BASE}/documents/${documentId}/preview?page=${page}`, { headers });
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
    if (response.status === 401) window.dispatchEvent(new CustomEvent('lumina:unauthorized'));
    throw new ApiError(pickDetail(data, 'No preview is available for this page.'), response.status);
  }
  return response.blob();
}

export function uploadDocument(file, { onProgress } = {}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${BASE}/documents/upload`);
    const token = getToken();
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    xhr.responseType = 'text';

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
      }
    };
    xhr.onload = () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
        return;
      }
      if (xhr.status === 401) window.dispatchEvent(new CustomEvent('lumina:unauthorized'));
      reject(new ApiError(pickDetail(data, `Upload failed (HTTP ${xhr.status}).`), xhr.status));
    };
    xhr.onerror = () => reject(new ApiError('Network error during upload. Is the backend running?', 0));
    xhr.ontimeout = () => reject(new ApiError('The upload timed out. Try again.', 0));
    xhr.timeout = 15 * 60 * 1000;

    const form = new FormData();
    form.append('file', file);
    xhr.send(form);
  });
}
