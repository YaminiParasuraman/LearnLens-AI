// API service for communicating with the FastAPI backend
const rawApiUrl = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');
const API_BASE = rawApiUrl ? `${rawApiUrl}/api` : '/api';
let videosRequestInFlight = null;
let videosRequestToken = null;

export const DATA_CHANGED_EVENT = 'learnlens:data-changed';

export function notifyDataChanged(resource, payload = null) {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(
      new CustomEvent(DATA_CHANGED_EVENT, { detail: { resource, payload } })
    );
  }
}

export function subscribeToDataChanges(resources, callback) {
  if (typeof window === 'undefined') return () => {};
  const subscribedResources = new Set(Array.isArray(resources) ? resources : [resources]);
  const handleDataChanged = (event) => {
    const resource = event.detail?.resource;
    if (resource === '*' || subscribedResources.has(resource)) {
      callback(resource, event.detail?.payload);
    }
  };
  window.addEventListener(DATA_CHANGED_EVENT, handleDataChanged);
  return () => window.removeEventListener(DATA_CHANGED_EVENT, handleDataChanged);
}

function isTokenExpired(token) {
  if (!token || typeof token !== 'string') return true;
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return true;
    const payload = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
    if (!payload.exp) return false;
    // Check if token expiration timestamp (in seconds) is in the past
    return Math.floor(Date.now() / 1000) >= payload.exp;
  } catch {
    return true;
  }
}

function getAuthHeader() {
  const token = localStorage.getItem('learnlens_token');
  if (!token || isTokenExpired(token)) {
    localStorage.removeItem('learnlens_token');
    return {};
  }
  return { 'Authorization': `Bearer ${token}` };
}

// ─── Authentication ──────────────────────────────────────

export async function loginUser({ email, password }) {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Login failed' }));
    throw new Error(err.detail || 'Login failed');
  }
  return res.json();
}

export async function registerUser({ full_name, email, password }) {
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ full_name, email, password })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Registration failed' }));
    throw new Error(err.detail || 'Registration failed');
  }
  return res.json();
}

export async function fetchCurrentUser(token) {
  const authToken = token || localStorage.getItem('learnlens_token');
  if (!authToken || authToken === 'undefined' || authToken === 'null' || isTokenExpired(authToken)) {
    localStorage.removeItem('learnlens_token');
    return null;
  }
  const res = await fetch(`${API_BASE}/auth/me`, {
    headers: { 'Authorization': `Bearer ${authToken}` }
  });
  if (!res.ok) {
    if (res.status === 401) {
      localStorage.removeItem('learnlens_token');
      return null;
    }
    throw new Error('Failed to fetch user');
  }
  return res.json();
}

export async function updateUserProfile({ full_name, email, display_name, avatar_data }) {
  const token = localStorage.getItem('learnlens_token');
  const res = await fetch(`${API_BASE}/auth/profile`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ full_name, email, display_name, avatar_data })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to update profile' }));
    throw new Error(err.detail || 'Failed to update profile');
  }
  const data = await res.json();
  notifyDataChanged('user');
  return data;
}

export async function updateUserPassword({ current_password, new_password }) {
  const token = localStorage.getItem('learnlens_token');
  const res = await fetch(`${API_BASE}/auth/password`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ current_password, new_password })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to update password' }));
    throw new Error(err.detail || 'Failed to update password');
  }
  return res.json();
}

export async function fetchUserPreferences() {
  const token = localStorage.getItem('learnlens_token');
  const res = await fetch(`${API_BASE}/auth/preferences`, {
    headers: { 'Authorization': `Bearer ${token}` }
  });
  if (!res.ok) throw new Error('Failed to fetch preferences');
  return res.json();
}

export async function saveUserPreferences(preferences) {
  const token = localStorage.getItem('learnlens_token');
  const res = await fetch(`${API_BASE}/auth/preferences`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ preferences })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to save preferences' }));
    throw new Error(err.detail || 'Failed to save preferences');
  }
  const data = await res.json();
  notifyDataChanged('preferences');
  return data;
}

export async function clearUserChatHistory() {
  const token = localStorage.getItem('learnlens_token');
  const res = await fetch(`${API_BASE}/auth/clear-history`, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}` }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to clear chat history' }));
    throw new Error(err.detail || 'Failed to clear chat history');
  }
  const data = await res.json();
  notifyDataChanged('conversations');
  return data;
}

export async function fetchStorageSummary() {
  const res = await fetch(`${API_BASE}/auth/storage`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to load storage information');
  return res.json();
}

export async function exportPersonalData() {
  const res = await fetch(`${API_BASE}/auth/export`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to export personal data');
  return res.blob();
}

export async function deleteUserAccount({ password, confirmation = 'DELETE' }) {
  const res = await fetch(`${API_BASE}/auth/account`, {
    method: 'DELETE',
    headers: {
      'Content-Type': 'application/json',
      ...getAuthHeader()
    },
    body: JSON.stringify({ password, confirmation })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to delete account' }));
    throw new Error(err.detail || 'Failed to delete account');
  }
  return res.json();
}

// ─── Videos ─────────────────────────────────────────────

export async function fetchVideos() {
  const headers = getAuthHeader();
  if (!headers.Authorization) return [];
  if (
    videosRequestInFlight &&
    videosRequestToken === headers.Authorization
  ) {
    return videosRequestInFlight;
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 15000);
  const request = (async () => {
    try {
      const res = await fetch(`${API_BASE}/videos`, {
        headers,
        signal: controller.signal
      });
      if (res.status === 401) {
        localStorage.removeItem('learnlens_token');
        return [];
      }
      if (!res.ok) throw new Error('Failed to fetch videos');
      return res.json();
    } catch (err) {
      if (err?.name === 'AbortError') {
        throw new Error('Loading videos timed out. Please try again.');
      }
      throw err;
    } finally {
      clearTimeout(timeoutId);
    }
  })();
  videosRequestInFlight = request;
  videosRequestToken = headers.Authorization;
  try {
    return await request;
  } finally {
    if (videosRequestInFlight === request) {
      videosRequestInFlight = null;
      videosRequestToken = null;
    }
  }
}

export async function fetchVideoDetail(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || `Failed to fetch video details (${res.status})`);
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function deleteVideo(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}`, {
    method: 'DELETE',
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to delete video');
  const data = await res.json();
  notifyDataChanged('videos');
  return data;
}

export async function fetchVideoStatus(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/status`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(err.detail || `Failed to fetch video status (${res.status})`);
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function retryVideoProcessing(videoId, frameInterval = 10) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/retry`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
      ...getAuthHeader()
    },
    body: new URLSearchParams({ frame_interval: String(frameInterval) })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to retry processing' }));
    throw new Error(err.detail || 'Failed to retry processing');
  }
  const data = await res.json();
  notifyDataChanged('videos');
  return data;
}

export async function fetchVideoFrames(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/frames`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch frames');
  return res.json();
}

export async function runOcrOnFrames(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/frames/ocr`, {
    method: 'POST',
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'OCR processing failed' }));
    throw new Error(err.detail || 'OCR processing failed');
  }
  const data = await res.json();
  notifyDataChanged('videos');
  return data;
}

export async function uploadVideo(file, onProgress, frameInterval = 10) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();
    formData.append('file', file);
    formData.append('frame_interval', String(frameInterval));

    xhr.open('POST', `${API_BASE}/videos/upload`);
    const token = localStorage.getItem('learnlens_token');
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }

    xhr.upload.addEventListener('progress', (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded / e.total) * 100));
      }
    });

    xhr.onload = () => {
      if (xhr.status === 201) {
        try {
          const data = JSON.parse(xhr.responseText);
          notifyDataChanged('videos');
          resolve(data);
        } catch (error) {
          reject(error);
        }
      } else {
        try {
          const err = JSON.parse(xhr.responseText);
          reject(new Error(err.detail || 'Upload failed'));
        } catch {
          reject(new Error(`Upload failed (${xhr.status})`));
        }
      }
    };

    xhr.onerror = () => reject(new Error('Network error during upload'));
    xhr.send(formData);
  });
}

export async function addYouTubeVideo({ url, title, frame_interval }) {
  const res = await fetch(`${API_BASE}/videos/youtube`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...getAuthHeader()
    },
    body: JSON.stringify({ url, title, frame_interval: frame_interval || 10 })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to add YouTube video' }));
    throw new Error(err.detail || 'Failed to add YouTube video');
  }
  const data = await res.json();
  notifyDataChanged('videos');
  return data;
}

// ─── Notes, Conversations, Quizzes ──────────────────────

export async function fetchNotes(videoId) {
  const url = videoId ? `${API_BASE}/notes?video_id=${videoId}` : `${API_BASE}/notes`;
  const res = await fetch(url, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch notes');
  return res.json();
}

export async function fetchVideoNotes(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/notes`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch video notes');
  return res.json();
}

export async function generateNotes(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/notes/generate`, {
    method: 'POST',
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to generate study notes' }));
    throw new Error(err.detail || 'Failed to generate study notes');
  }
  const data = await res.json();
  notifyDataChanged('notes');
  return data;
}

export async function downloadVideoNotes(videoId, format) {
  if (!['pdf', 'docx'].includes(format)) {
    throw new Error('Unsupported study notes export format');
  }
  const res = await fetch(`${API_BASE}/videos/${videoId}/notes/export/${format}`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to export study notes' }));
    throw new Error(err.detail || 'Failed to export study notes');
  }
  const disposition = res.headers.get('Content-Disposition') || '';
  const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1];
  return {
    blob: await res.blob(),
    filename: filename || `study-notes.${format}`
  };
}

export async function fetchConversations(videoId) {
  const url = videoId
    ? `${API_BASE}/conversations?video_id=${videoId}`
    : `${API_BASE}/conversations`;
  const res = await fetch(url, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch conversations');
  return res.json();
}

export async function fetchConversationDetail(conversationId) {
  const res = await fetch(`${API_BASE}/conversations/${conversationId}`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch conversation detail');
  return res.json();
}

export async function deleteConversation(conversationId) {
  const res = await fetch(`${API_BASE}/conversations/${conversationId}`, {
    method: 'DELETE',
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to delete conversation');
  const data = await res.json();
  notifyDataChanged('conversations');
  return data;
}

export async function fetchQuizzes(videoId) {
  const url = videoId ? `${API_BASE}/quizzes?video_id=${videoId}` : `${API_BASE}/quizzes`;
  const res = await fetch(url, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch quizzes');
  return res.json();
}

export async function fetchVideoQuizzes(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/quizzes`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch video quizzes');
  return res.json();
}

export async function generateQuizzes(videoId, numQuestions = 4) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/quizzes/generate?num_questions=${numQuestions}`, {
    method: 'POST',
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to generate quiz' }));
    throw new Error(err.detail || 'Failed to generate quiz');
  }
  const data = await res.json();
  notifyDataChanged('quizzes');
  return data;
}

export async function submitQuizAnswers(videoId, answers) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/quizzes/submit`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...getAuthHeader()
    },
    body: JSON.stringify({ answers })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to submit quiz answers' }));
    throw new Error(err.detail || 'Failed to submit quiz answers');
  }
  const data = await res.json();
  notifyDataChanged('quizzes');
  return data;
}

// ─── RAG Chat ────────────────────────────────────────────

export async function sendChatMessage({ video_id, question, top_k = 3, conversation_id = null }) {
  const res = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...getAuthHeader()
    },
    body: JSON.stringify({
      video_id,
      question,
      top_k,
      conversation_id
    })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Chat request failed' }));
    throw new Error(err.detail || 'Chat request failed');
  }
  const data = await res.json();
  notifyDataChanged('conversations');
  return data;
}

// ─── Search ─────────────────────────────────────────────

export async function searchContent(query, { signal } = {}) {
  const q = encodeURIComponent((query || '').trim());
  if (!q) return { results: [] };
  const res = await fetch(`${API_BASE}/search?q=${q}`, {
    headers: { ...getAuthHeader() },
    signal,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Search failed' }));
    throw new Error(err.detail || 'Search failed');
  }
  return res.json();
}

export async function fetchVideoChunks(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/chunks`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch video chunks');
  return res.json();
}

// ─── URL Helpers ────────────────────────────────────────

export function getVideoStreamUrl(videoId) {
  const token = localStorage.getItem('learnlens_token');
  return token
    ? `${API_BASE}/videos/${videoId}/stream?token=${encodeURIComponent(token)}`
    : `${API_BASE}/videos/${videoId}/stream`;
}

export function getFrameImageUrl(videoId, frameId) {
  const token = localStorage.getItem('learnlens_token');
  return token
    ? `${API_BASE}/videos/${videoId}/frames/${frameId}/image?token=${encodeURIComponent(token)}`
    : `${API_BASE}/videos/${videoId}/frames/${frameId}/image`;
}
