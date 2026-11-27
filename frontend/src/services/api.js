// API service for communicating with the FastAPI backend
const rawApiUrl = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');
const API_BASE = rawApiUrl ? `${rawApiUrl}/api` : '/api';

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

export async function updateUserProfile({ full_name, email }) {
  const token = localStorage.getItem('learnlens_token');
  const res = await fetch(`${API_BASE}/auth/profile`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ full_name, email })
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to update profile' }));
    throw new Error(err.detail || 'Failed to update profile');
  }
  return res.json();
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
  return res.json();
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
  return res.json();
}

// ─── Videos ─────────────────────────────────────────────

export async function fetchVideos() {
  const headers = getAuthHeader();
  if (!headers.Authorization) return [];
  const res = await fetch(`${API_BASE}/videos`, {
    headers
  });
  if (res.status === 401) {
    localStorage.removeItem('learnlens_token');
    return [];
  }
  if (!res.ok) throw new Error('Failed to fetch videos');
  return res.json();
}

export async function fetchVideoDetail(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch video details');
  return res.json();
}

export async function deleteVideo(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}`, {
    method: 'DELETE',
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to delete video');
  return res.json();
}

export async function fetchVideoStatus(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/status`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to fetch video status');
  return res.json();
}

export async function retryVideoProcessing(videoId) {
  const res = await fetch(`${API_BASE}/videos/${videoId}/retry`, {
    method: 'POST',
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to retry processing' }));
    throw new Error(err.detail || 'Failed to retry processing');
  }
  return res.json();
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
  return res.json();
}

export async function uploadVideo(file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();
    formData.append('file', file);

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
        resolve(JSON.parse(xhr.responseText));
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
  return res.json();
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
  return res.json();
}

export function getNotesDownloadUrl(videoId) {
  const token = localStorage.getItem('learnlens_token');
  return token
    ? `${API_BASE}/videos/${videoId}/notes/download?token=${encodeURIComponent(token)}`
    : `${API_BASE}/videos/${videoId}/notes/download`;
}

export async function downloadNotes(videoId, filename = 'Study_Notes.md') {
  const res = await fetch(`${API_BASE}/videos/${videoId}/notes/download`, {
    headers: { ...getAuthHeader() }
  });
  if (!res.ok) throw new Error('Failed to download notes');
  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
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
  return res.json();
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
  return res.json();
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
  return res.json();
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
  return res.json();
}

// ─── Search ─────────────────────────────────────────────

export async function searchContent(query) {
  const q = encodeURIComponent((query || '').trim());
  if (!q) return { results: [] };
  const res = await fetch(`${API_BASE}/search?q=${q}`, {
    headers: { ...getAuthHeader() }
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
