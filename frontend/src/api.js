const API_BASE = 'http://localhost:8000/api/v1';
const KEY_STORAGE = 'aegisnet_api_key';

export const getApiKey = () => localStorage.getItem(KEY_STORAGE) || '';
export const setApiKey = (key) => localStorage.setItem(KEY_STORAGE, key.trim());
export const clearApiKey = () => localStorage.removeItem(KEY_STORAGE);

async function request(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  const config = {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${getApiKey()}`,
      ...(options.headers || {}),
    },
  };
  const response = await fetch(url, config);
  if (response.status === 401) {
    clearApiKey();
    window.dispatchEvent(new Event('aegisnet-auth-required'));
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }
  return response.json();
}

export const api = {
  // Health
  health: () => request('/health'),

  // Chat
  chat: (data) => request('/chat', { method: 'POST', body: JSON.stringify(data) }),

  // Models
  getModels: () => request('/models'),

  // Logs
  getLogs: (params = {}) => {
    const query = new URLSearchParams(params).toString();
    return request(`/logs${query ? '?' + query : ''}`);
  },

  // Analytics
  getAnalytics: () => request('/analytics'),
};
