/**
 * Unified API client for SheSafe 5.0 backend.
 * - Uses Bearer token auth from SecureStore.
 * - Enforces request timeouts via AbortController.
 * - Handles 401 session expiry globally via registered callback.
 * - Supports both JSON and multipart/form-data file uploads.
 */
import { API_BASE, API_TIMEOUT_MS, getApiConfigError } from '../config';
import { getAuthToken } from './storage';

let unauthorizedHandler = null;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

export class ApiError extends Error {
  constructor(message, status = 0, code = null, data = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.data = data;
  }
}

async function request(path, options = {}) {
  const configErr = getApiConfigError();
  if (configErr) {
    throw new ApiError(configErr, 0, 'config_error');
  }

  const {
    method = 'GET',
    body = null,
    auth = true,
    isMultipart = false,
    timeoutMs = API_TIMEOUT_MS,
  } = options;

  const headers = { Accept: 'application/json' };
  if (!isMultipart && body !== null) {
    headers['Content-Type'] = 'application/json';
  }

  if (auth) {
    const token = await getAuthToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: isMultipart ? body : body !== null ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch (err) {
    if (err && err.name === 'AbortError') {
      throw new ApiError(
        'Request timed out. Please check your internet connection and backend server.',
        0,
        'timeout'
      );
    }
    throw new ApiError(
      'Unable to reach the Nari Suraksha & Sahayata Portal server. Check your network connection and EXPO_PUBLIC_API_URL.',
      0,
      'network_error'
    );
  } finally {
    clearTimeout(timeoutId);
  }

  let data = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  if (response.status === 401 && auth && typeof unauthorizedHandler === 'function') {
    unauthorizedHandler();
  }

  if (!response.ok || (data && data.success === false)) {
    const msg =
      (data && data.message) ||
      (response.status === 401
        ? 'Your session has expired. Please sign in again.'
        : `Server error (${response.status}). Please try again.`);
    throw new ApiError(msg, response.status, data ? data.code : null, data);
  }

  return data;
}

export const api = {
  health: () => request('/api/health/', { auth: false }),
  config: () => request('/api/config/', { auth: false }),

  login: (username, password, deviceName = 'Nari Suraksha & Sahayata Portal Mobile') =>
    request('/api/auth/login/', {
      method: 'POST',
      auth: false,
      body: { username, password, device_name: deviceName },
    }),

  register: (payload) =>
    request('/api/auth/register/', {
      method: 'POST',
      auth: false,
      body: payload,
    }),

  logout: () => request('/api/auth/logout/', { method: 'POST', auth: true }),
  me: () => request('/api/auth/me/', { method: 'GET', auth: true }),
  dashboard: () => request('/api/dashboard/', { method: 'GET', auth: true }),

  // Trusted Contacts
  listContacts: () => request('/api/contacts/'),
  addContact: (payload) => request('/api/contacts/', { method: 'POST', body: payload }),
  updateContact: (id, payload) =>
    request(`/api/contacts/${id}/`, { method: 'PATCH', body: payload }),
  setPrimaryContact: (id) =>
    request(`/api/contacts/${id}/set-primary/`, { method: 'POST' }),
  deleteContact: (id) =>
    request(`/api/contacts/${id}/`, { method: 'DELETE' }),

  // SOS Alerts
  listSOSAlerts: () => request('/api/sos/'),
  triggerSOS: (payload) => request('/api/sos/', { method: 'POST', body: payload }),
  resolveSOS: (id) => request(`/api/sos/${id}/resolve/`, { method: 'POST' }),
  cancelSOS: (id) => request(`/api/sos/${id}/cancel/`, { method: 'POST' }),

  // Safety Check-Ins
  listCheckIns: () => request('/api/checkins/'),
  createCheckIn: (payload) => request('/api/checkins/', { method: 'POST', body: payload }),
  completeCheckIn: (id) => request(`/api/checkins/${id}/complete/`, { method: 'POST' }),
  cancelCheckIn: (id) => request(`/api/checkins/${id}/cancel/`, { method: 'POST' }),

  // Incident / Safety Reports
  listReports: () => request('/api/reports/'),
  submitReport: (formData) =>
    request('/api/reports/', {
      method: 'POST',
      body: formData,
      isMultipart: true,
      timeoutMs: 30000,
    }),
  deleteReport: (id) => request(`/api/reports/${id}/`, { method: 'DELETE' }),
};
