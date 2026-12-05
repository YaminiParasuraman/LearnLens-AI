import React, { useState, useEffect } from 'react';
import {
  Library,
  Search,
  Play,
  Sparkles,
  FileText,
  Trophy,
  Trash2,
  MoreVertical,
  Clock,
  Calendar,
  Youtube,
  Film,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Plus,
  X
} from 'lucide-react';
import { fetchVideos, deleteVideo, subscribeToDataChanges } from '../services/api';

function getYouTubeThumbnail(url) {
  if (!url) return null;
  const match = url.match(/(?:v=|\/embed\/|youtu\.be\/|\/v\/|\/shorts\/)([a-zA-Z0-9_-]{11})/);
  return match ? `https://img.youtube.com/vi/${match[1]}/mqdefault.jpg` : null;
}

function formatDuration(seconds) {
  if (typeof seconds !== 'number' || isNaN(seconds) || seconds <= 0) return null;
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

function StatusBadge({ status }) {
  const styles = {
    Completed: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30',
    Processing: 'bg-blue-500/20 text-blue-300 border-blue-500/30',
    Uploaded: 'bg-amber-500/20 text-amber-300 border-amber-500/30',
    Failed: 'bg-red-500/20 text-red-300 border-red-500/30'
  };
  return (
    <span className={`inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full border ${styles[status] || styles.Uploaded}`}>
      {status === 'Processing' && <Loader2 className="w-2.5 h-2.5 animate-spin" />}
      {status === 'Completed' && <CheckCircle2 className="w-2.5 h-2.5" />}
      {status === 'Failed' && <AlertCircle className="w-2.5 h-2.5" />}
      {status}
    </span>
  );
}

export default function VideoLibraryPage({ onOpenVideo, onNavigate }) {
  const [videos, setVideos] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [openMenuId, setOpenMenuId] = useState(null);
  const [videoToDelete, setVideoToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const loadVideos = () => {
      fetchVideos()
        .then((list) => {
          if (!cancelled) setVideos(Array.isArray(list) ? list : []);
        })
        .catch((err) => {
          if (!cancelled) setError(err.message || 'Failed to load video library');
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    };
    loadVideos();
    const unsubscribe = subscribeToDataChanges('videos', loadVideos);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  const filteredVideos = videos.filter((v) => {
    const matchesStatus = statusFilter === 'All' || v.status === statusFilter;
    const q = searchQuery.trim().toLowerCase();
    const matchesSearch = !q || (v.title || '').toLowerCase().includes(q);
    return matchesStatus && matchesSearch;
  });

  const handleConfirmDelete = async () => {
    if (!videoToDelete || deleting) return;
    setDeleting(true);
    try {
      await deleteVideo(videoToDelete.id);
      setVideos((prev) => prev.filter((v) => v.id !== videoToDelete.id));
      setVideoToDelete(null);
    } catch (err) {
      setError(err.message || 'Failed to delete video');
      setVideoToDelete(null);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="p-3.5 sm:p-4 md:p-6 max-w-6xl mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-400 shrink-0">
            <Library className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-lg sm:text-xl font-bold text-white tracking-tight">Video Library</h1>
            <p className="text-xs text-slate-400">
              {videos.length} {videos.length === 1 ? 'lecture' : 'lectures'} in your account
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('upload')}
            className="flex-1 sm:flex-none inline-flex items-center justify-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition cursor-pointer min-h-[44px]"
          >
            <Plus className="w-4 h-4" />
            <span>Upload</span>
          </button>
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('youtube')}
            className="flex-1 sm:flex-none inline-flex items-center justify-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-[#121827] hover:bg-slate-800 border border-slate-700 text-slate-200 text-xs font-semibold transition cursor-pointer min-h-[44px]"
          >
            <Youtube className="w-4 h-4 text-rose-400" />
            <span>YouTube</span>
          </button>
        </div>
      </div>

      {/* Search & Filter Bar */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search your lectures..."
            aria-label="Search videos"
            className="w-full pl-10 pr-9 py-2.5 bg-[#121827] border border-slate-800 rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500 transition"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              aria-label="Clear search"
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0">
          {['All', 'Completed', 'Processing', 'Failed'].map((status) => (
            <button
              key={status}
              type="button"
              onClick={() => setStatusFilter(status)}
              className={`px-3 py-2 rounded-xl text-xs font-medium whitespace-nowrap transition cursor-pointer min-h-[40px] ${
                statusFilter === status
                  ? 'bg-indigo-600 text-white'
                  : 'bg-[#121827] text-slate-400 hover:text-white border border-slate-800'
              }`}
            >
              {status}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Video Cards Grid */}
      {loading ? (
        <div className="py-16 flex flex-col items-center justify-center text-slate-400 gap-3">
          <Loader2 className="w-8 h-8 animate-spin text-indigo-500" />
          <p className="text-xs">Loading your video library…</p>
        </div>
      ) : filteredVideos.length === 0 ? (
        <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-10 text-center space-y-3">
          <Film className="w-10 h-10 text-slate-600 mx-auto" />
          <p className="text-sm font-semibold text-white">No videos found</p>
          <p className="text-xs text-slate-400 max-w-sm mx-auto">
            {searchQuery || statusFilter !== 'All'
              ? 'Try clearing your search or status filter.'
              : 'Upload a lecture video or import a YouTube URL to get started.'}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredVideos.map((video) => {
            const thumb = getYouTubeThumbnail(video.source_url || video.file_path);
            const durationStr = formatDuration(video.duration);
            const dateStr = video.created_at
              ? new Date(video.created_at).toLocaleDateString(undefined, {
                  month: 'short',
                  day: 'numeric',
                  year: 'numeric'
                })
              : null;

            return (
              <div
                key={video.id}
                onClick={() => onOpenVideo && onOpenVideo(video.id)}
                className="group bg-[#121827] border border-slate-800/80 hover:border-indigo-500/40 rounded-2xl overflow-hidden shadow-md transition cursor-pointer flex flex-col"
              >
                {/* Thumbnail */}
                <div className="relative aspect-video bg-[#090d16] overflow-hidden">
                  {thumb ? (
                    <img
                      src={thumb}
                      alt={video.title}
                      className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-200"
                    />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center bg-gradient-to-br from-[#EEF2FF] via-[#F8FAFC] to-[#F5F3FF] dark:from-indigo-950/60 dark:via-[#0d121f] dark:to-purple-950/40">
                      <Film className="w-10 h-10 text-[#2563EB]/60 dark:text-indigo-400/60" />
                    </div>
                  )}

                  <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent" />

                  <div className="absolute top-2.5 left-2.5">
                    <StatusBadge status={video.status} />
                  </div>

                  {durationStr && (
                    <span className="absolute bottom-2.5 right-2.5 px-2 py-0.5 rounded-md bg-black/75 text-white text-[11px] font-mono">
                      {durationStr}
                    </span>
                  )}

                  <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                    <div className="w-12 h-12 rounded-full bg-indigo-600/90 text-white flex items-center justify-center shadow-lg">
                      <Play className="w-5 h-5 fill-current ml-0.5" />
                    </div>
                  </div>
                </div>

                {/* Card Body */}
                <div className="p-3.5 flex-1 flex flex-col justify-between gap-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="text-sm font-semibold text-white line-clamp-2 leading-snug">
                        {video.title}
                      </h3>
                      {dateStr && (
                        <p className="text-[11px] text-slate-400 mt-1 flex items-center gap-1">
                          <Calendar className="w-3 h-3" />
                          <span>{dateStr}</span>
                        </p>
                      )}
                    </div>

                    {/* Action Menu */}
                    <div className="relative shrink-0" onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        aria-label="Video actions"
                        onClick={() => setOpenMenuId(openMenuId === video.id ? null : video.id)}
                        className="p-2 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800 transition cursor-pointer"
                      >
                        <MoreVertical className="w-4 h-4" />
                      </button>

                      {openMenuId === video.id && (
                        <div className="absolute right-0 mt-1 w-44 bg-[#0f1424] border border-slate-700 rounded-xl shadow-2xl py-1 z-30">
                          <button
                            type="button"
                            onClick={() => {
                              setOpenMenuId(null);
                              onOpenVideo && onOpenVideo(video.id);
                            }}
                            className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-slate-200 hover:bg-slate-800 text-left cursor-pointer"
                          >
                            <Play className="w-3.5 h-3.5 text-indigo-400" />
                            <span>Open &amp; Learn</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setOpenMenuId(null);
                              onNavigate && onNavigate('assistant', video.id);
                            }}
                            className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-slate-200 hover:bg-slate-800 text-left cursor-pointer"
                          >
                            <Sparkles className="w-3.5 h-3.5 text-purple-400" />
                            <span>Ask AI Assistant</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setOpenMenuId(null);
                              onNavigate && onNavigate('notes', video.id);
                            }}
                            className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-slate-200 hover:bg-slate-800 text-left cursor-pointer"
                          >
                            <FileText className="w-3.5 h-3.5 text-emerald-400" />
                            <span>Study Notes</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setOpenMenuId(null);
                              onNavigate && onNavigate('quiz', video.id);
                            }}
                            className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-slate-200 hover:bg-slate-800 text-left cursor-pointer"
                          >
                            <Trophy className="w-3.5 h-3.5 text-amber-400" />
                            <span>Take Quiz</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setOpenMenuId(null);
                              setVideoToDelete(video);
                            }}
                            className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-red-400 hover:bg-red-500/10 text-left border-t border-slate-800 mt-1 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            <span>Delete</span>
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {videoToDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-[#121827] border border-slate-700/80 rounded-2xl max-w-sm w-full p-5 shadow-2xl space-y-4">
            <h3 className="text-base font-semibold text-white">Delete Video?</h3>
            <p className="text-xs text-slate-300 leading-relaxed">
              Are you sure you want to delete <strong className="text-white">{videoToDelete.title}</strong>?
            </p>
            <div className="flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setVideoToDelete(null)}
                disabled={deleting}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-300 bg-slate-800 hover:bg-slate-700 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={deleting}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-red-600 hover:bg-red-500 flex items-center gap-1.5 cursor-pointer"
              >
                {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>{deleting ? 'Deleting…' : 'Delete'}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
