import axios from 'axios';

export const AUTH_TOKEN_KEY = 'fruitvision_token_v1';

const client = axios.create({
  baseURL: '',
  timeout: 30000,
});

export function getStoredToken() {
  try {
    return localStorage.getItem(AUTH_TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      localStorage.setItem(AUTH_TOKEN_KEY, token);
    } else {
      localStorage.removeItem(AUTH_TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

client.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

client.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const detail =
      error?.response?.data?.detail ||
      error?.response?.data?.message ||
      error?.message ||
      'Request failed';
    return Promise.reject(new Error(detail));
  }
);

export const api = {
  // Authentication & Account
  register: (body) => client.post('/api/auth/register', body),
  login: (body) => client.post('/api/auth/login', body),
  logout: () => client.post('/api/auth/logout'),
  getMe: () => client.get('/api/auth/me'),
  updateProfile: (body) => client.put('/api/auth/profile', body),
  changePassword: (body) => client.put('/api/auth/password', body),
  listUsers: () => client.get('/api/auth/users'),

  // System Health
  getHealth: () => client.get('/api/health'),

  // Camera
  detectCameras: () => client.get('/api/camera/detect'),
  getCameraStatus: () => client.get('/api/camera/status'),
  connectCamera: (body) => client.post('/api/camera/connect', body),
  disconnectCamera: (force = false) => client.post('/api/camera/disconnect', { force }),
  reconnectCamera: () => client.post('/api/camera/reconnect'),

  // Videos
  uploadVideo: (file, onProgress) => {
    const formData = new FormData();
    formData.append('file', file);
    return client.post('/api/videos/upload', formData, {
      timeout: 0,
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (evt) => {
        if (evt.total && typeof onProgress === 'function') {
          onProgress(Math.round((evt.loaded / evt.total) * 100));
        }
      },
    });
  },
  listVideos: () => client.get('/api/videos'),

  // Processing pipeline
  getProcessingStatus: () => client.get('/api/processing/status'),
  startProcessing: (body) => client.post('/api/processing/start', body),
  detectPhoto: (file, boundary) => {
    const formData = new FormData();
    formData.append('file', file);
    if (boundary) {
      if (boundary.orientation) formData.append('orientation', boundary.orientation);
      if (boundary.position != null) formData.append('position', String(boundary.position));
      if (boundary.direction) formData.append('direction', boundary.direction);
      if (boundary.counting_mode) formData.append('counting_mode', boundary.counting_mode);
    }
    return client.post('/api/processing/photo', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  pauseProcessing: () => client.post('/api/processing/pause'),
  resumeProcessing: () => client.post('/api/processing/resume'),
  stopProcessing: () => client.post('/api/processing/stop'),
  resetProcessing: () => client.post('/api/processing/reset'),
  updateBoundary: (boundary) => client.put('/api/processing/boundary', boundary),
  updateDetectionSettings: (settings) => client.put('/api/processing/settings', settings),
  getProcessedVideoDownloadUrl: (sessionId) => {
    const token = getStoredToken();
    const qs = token ? `?token=${encodeURIComponent(token)}` : '';
    return `/api/processing/video/${encodeURIComponent(sessionId)}/download${qs}`;
  },
  getProcessedPhotoDownloadUrl: (sessionId) => {
    const token = getStoredToken();
    const qs = token ? `?token=${encodeURIComponent(token)}` : '';
    return `/api/processing/photo/${encodeURIComponent(sessionId)}/download${qs}`;
  },

  // Dashboard
  getDashboardStats: () => client.get('/api/dashboard/stats'),
  getOverview: () => client.get('/api/dashboard/overview'),

  // History & Aggregated Reports
  listSessions: (inputSource = '') =>
    client.get('/api/history/sessions', {
      params: inputSource ? { input_source: inputSource } : undefined,
    }),
  getSessionDetail: (sessionId) =>
    client.get(`/api/history/sessions/${encodeURIComponent(sessionId)}`),
  deleteSession: (sessionId) =>
    client.delete(`/api/history/sessions/${encodeURIComponent(sessionId)}`),
  getReports: (period = 'daily', inputSource = '', extra = {}) =>
    client.get('/api/history/reports', {
      params: {
        period,
        ...(inputSource ? { input_source: inputSource } : {}),
        ...(extra.date_from ? { date_from: extra.date_from } : {}),
        ...(extra.date_to ? { date_to: extra.date_to } : {}),
        ...(extra.search ? { search: extra.search } : {}),
        ...(extra.record_audit ? { record_audit: true } : {}),
      },
    }),
  getReportDownloadUrl: (period = 'daily', format = 'csv', inputSource = '', extra = {}) => {
    const qs = new URLSearchParams({ period, format });
    if (inputSource) qs.set('input_source', inputSource);
    if (extra.date_from) qs.set('date_from', extra.date_from);
    if (extra.date_to) qs.set('date_to', extra.date_to);
    if (extra.search) qs.set('search', extra.search);
    const token = getStoredToken();
    if (token) qs.set('token', token);
    return `/api/history/reports/download?${qs.toString()}`;
  },
  getSessionDownloadUrl: (sessionId, format = 'csv') => {
    const token = getStoredToken();
    const qs = new URLSearchParams({ format });
    if (token) qs.set('token', token);
    return `/api/history/sessions/${encodeURIComponent(sessionId)}/download?${qs.toString()}`;
  },

  // Audit Logs
  getAuditLogs: (params = {}) => client.get('/api/audit-logs', { params }),
  getAuditLogDetail: (logId) => client.get(`/api/audit-logs/${encodeURIComponent(logId)}`),
};
