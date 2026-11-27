import React, { useState, useEffect, useRef } from 'react';
import {
  Clapperboard,
  Play,
  Volume2,
  Settings,
  Maximize,
  Loader2,
  Film,
  AlertCircle,
  Clock,
  Search,
  Youtube,
  Trash2,
  CheckCircle2,
  Eye,
  EyeOff
} from 'lucide-react';
import LectureFrameMock from './LectureFrameMock';
import VisualFramesGallery from './VisualFramesGallery';
import { fetchVideos, fetchVideoDetail, fetchVideoStatus, retryVideoProcessing, getVideoStreamUrl, deleteVideo, fetchUserPreferences, saveUserPreferences } from '../../services/api';

function getYouTubeEmbedUrl(url, seekSeconds = null) {
  if (!url) return null;
  const match = url.match(/(?:v=|\/embed\/|youtu\.be\/|\/v\/|\/shorts\/)([a-zA-Z0-9_-]{11})/);
  if (!match) return null;
  const base = `https://www.youtube.com/embed/${match[1]}?enablejsapi=1`;
  return typeof seekSeconds === 'number' && seekSeconds > 0
    ? `${base}&start=${Math.floor(seekSeconds)}&autoplay=1`
    : base;
}

function formatDuration(seconds) {
  if (typeof seconds !== 'number' || isNaN(seconds) || seconds < 0) return '00:00';
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) {
    return `${h.toString().padStart(2, '0')}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  }
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

function parseUtcMs(ts) {
  if (!ts) return Date.now();
  const hasTz = /[zZ]|[+-]\d{2}:?\d{2}$/.test(ts);
  const ms = new Date(hasTz ? ts : `${ts}Z`).getTime();
  return isNaN(ms) ? Date.now() : ms;
}

function StatusBadge({ status }) {
  const styles = {
    Completed: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
    Processing: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
    Uploaded: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
    Failed: 'bg-red-500/20 text-red-400 border-red-500/30'
  };
  return (
    <span className={`text-[10px] px-2 py-0.5 rounded-full border ${styles[status] || styles.Uploaded}`}>
      {status}
    </span>
  );
}

export default function VideoSection({ onSeekTimestamp, seekTimestamp, onVideoSelect, onVideoDeleted, externalVideoId = null }) {
  const [activeTab, setActiveTab] = useState('transcript');
  const [selectedTimestamp, setSelectedTimestamp] = useState(null);
  const [videos, setVideos] = useState([]);
  const [selectedVideo, setSelectedVideo] = useState(null);
  const [videoDetail, setVideoDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [videoError, setVideoError] = useState(false);
  const [currentPlaybackTime, setCurrentPlaybackTime] = useState(0);
  const [youtubeSeekTime, setYoutubeSeekTime] = useState(null);
  const [transcriptSearch, setTranscriptSearch] = useState('');
  const [videoToDelete, setVideoToDelete] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteSuccess, setDeleteSuccess] = useState('');
  const [deleteError, setDeleteError] = useState('');
  const [lastSavedTime, setLastSavedTime] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [processingDuration, setProcessingDuration] = useState(null);
  const [jobStage, setJobStage] = useState('');
  const [isStuck, setIsStuck] = useState(false);
  const [statusError, setStatusError] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [visibility, setVisibility] = useState({
    showTranscript: true,
    showExtractedFrames: true,
    showOcrText: true,
    showProcessingDetails: true
  });

  // Load user visibility preferences on mount
  useEffect(() => {
    fetchUserPreferences()
      .then((pref) => {
        if (pref && typeof pref === 'object') {
          setVisibility({
            showTranscript: pref.showTranscript !== undefined ? pref.showTranscript : true,
            showExtractedFrames: pref.showExtractedFrames !== undefined ? pref.showExtractedFrames : true,
            showOcrText: pref.showOcrText !== undefined ? pref.showOcrText : true,
            showProcessingDetails: pref.showProcessingDetails !== undefined ? pref.showProcessingDetails : true
          });
        }
      })
      .catch(() => {});
  }, []);

  const toggleVisibility = async (key) => {
    const next = { ...visibility, [key]: !visibility[key] };
    setVisibility(next);
    try {
      const current = await fetchUserPreferences().catch(() => ({}));
      await saveUserPreferences({ ...(current || {}), ...next });
    } catch {}
  };

  const videoPlayerRef = useRef(null);

  // Load video list
  useEffect(() => {
    async function load() {
      try {
        const list = await fetchVideos();
        setVideos(list);
        const completed = list.find((v) => v.status === 'Completed');
        setSelectedVideo(completed || list[0] || null);
      } catch (err) {
        console.error('Failed to load videos:', err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  // Sync external video selection from TopNav search/notifications
  useEffect(() => {
    if (externalVideoId && videos.length > 0) {
      const found = videos.find((v) => v.id === externalVideoId);
      if (found) setSelectedVideo(found);
    }
  }, [externalVideoId, videos]);

  // Load detail when selected video changes
  useEffect(() => {
    setVideoError(false);
    if (!selectedVideo) {
      setVideoDetail(null);
      setLastSavedTime(0);
      return;
    }
    try {
      const saved = localStorage.getItem(`learnlens_playback_${selectedVideo.id}`);
      setLastSavedTime(saved ? parseFloat(saved) || 0 : 0);
    } catch {
      setLastSavedTime(0);
    }
    if (onVideoSelect) {
      onVideoSelect(selectedVideo.id);
    }
    let cancelled = false;
    async function loadDetail() {
      try {
        const detail = await fetchVideoDetail(selectedVideo.id);
        if (!cancelled) setVideoDetail(detail);
      } catch (err) {
        console.error('Failed to load video detail:', err);
      }
    }
    loadDetail();

    // Poll if processing
    let interval = null;
    if (selectedVideo.status === 'Processing' || selectedVideo.status === 'Uploaded') {
      interval = setInterval(async () => {
        try {
          const list = await fetchVideos();
          const updated = list.find((v) => v.id === selectedVideo.id);
          if (updated && updated.status !== selectedVideo.status) {
            setSelectedVideo(updated);
            setVideos(list);
            const detail = await fetchVideoDetail(selectedVideo.id);
            if (!cancelled) setVideoDetail(detail);
          }
        } catch {}
      }, 3000);
    }

    return () => {
      cancelled = true;
      if (interval) clearInterval(interval);
    };
  }, [selectedVideo?.id, selectedVideo?.status]);

  // Track real elapsed time from backend processing_started_at & poll backend status
  useEffect(() => {
    if (!selectedVideo) {
      setElapsedSeconds(0);
      setProcessingDuration(null);
      setIsStuck(false);
      setStatusError(false);
      setJobStage('');
      return;
    }

    if (selectedVideo.status !== 'Processing' && selectedVideo.status !== 'Uploaded') {
      setIsStuck(false);
      setStatusError(false);
      setJobStage('');
      fetchVideoStatus(selectedVideo.id)
        .then((st) => {
          if (typeof st.elapsed_seconds === 'number' && st.elapsed_seconds > 0) {
            setProcessingDuration(st.elapsed_seconds);
            setElapsedSeconds(st.elapsed_seconds);
          } else {
            setProcessingDuration(null);
            setElapsedSeconds(0);
          }
        })
        .catch(() => {});
      return;
    }

    setProcessingDuration(null);
    let startedMs = parseUtcMs(selectedVideo.created_at);
    const updateTick = () => {
      if (selectedVideo.status === 'Processing') {
        setElapsedSeconds(Math.max(0, Math.floor((Date.now() - startedMs) / 1000)));
      }
    };
    const tickTimer = setInterval(updateTick, 1000);

    const pollStatus = async () => {
      try {
        const st = await fetchVideoStatus(selectedVideo.id);
        setStatusError(false);
        if (st.processing_started_at) {
          startedMs = parseUtcMs(st.processing_started_at);
        }
        if (typeof st.elapsed_seconds === 'number') setElapsedSeconds(st.elapsed_seconds);
        if (st.current_stage) setJobStage(st.current_stage);
        setIsStuck(Boolean(st.is_stuck));
      } catch {
        setStatusError(true);
      }
    };
    pollStatus();
    const pollTimer = setInterval(pollStatus, 1500);

    return () => {
      clearInterval(tickTimer);
      clearInterval(pollTimer);
    };
  }, [selectedVideo?.id, selectedVideo?.status, selectedVideo?.created_at]);

  const handleRetryProcessing = async () => {
    if (!selectedVideo || retrying) return;
    setRetrying(true);
    try {
      await retryVideoProcessing(selectedVideo.id);
      setSelectedVideo((prev) => (prev ? { ...prev, status: 'Uploaded', error_message: null } : prev));
      setIsStuck(false);
      setStatusError(false);
    } catch (err) {
      setDeleteError(err.message || 'Failed to retry processing.');
    } finally {
      setRetrying(false);
    }
  };

  // Handle seeking triggered from outside (e.g. AI evidence, study notes)
  useEffect(() => {
    if (typeof seekTimestamp === 'number') {
      if (videoPlayerRef.current) {
        videoPlayerRef.current.currentTime = seekTimestamp;
        videoPlayerRef.current.play().catch(() => {});
      }
      setYoutubeSeekTime(seekTimestamp);
      setSelectedTimestamp(formatDuration(seekTimestamp));
    }
  }, [seekTimestamp]);

  const handleTimeClick = (timeStr, seconds) => {
    setSelectedTimestamp(timeStr);
    if (videoPlayerRef.current) {
      videoPlayerRef.current.currentTime = seconds;
      videoPlayerRef.current.play().catch(() => {});
    }
    setYoutubeSeekTime(seconds);
    if (onSeekTimestamp) {
      onSeekTimestamp(seconds);
    }
  };

  const handleTimeUpdate = () => {
    if (videoPlayerRef.current) {
      const t = videoPlayerRef.current.currentTime;
      setCurrentPlaybackTime(t);
      if (selectedVideo?.id && t > 5) {
        try {
          localStorage.setItem(`learnlens_playback_${selectedVideo.id}`, String(Math.floor(t)));
        } catch {}
      }
    }
  };

  if (loading) {
    return (
      <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-10 flex items-center justify-center">
        <Loader2 className="w-6 h-6 text-slate-400 animate-spin" />
      </div>
    );
  }

  if (videos.length === 0) {
    return (
      <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-10 text-center">
        <Film className="w-10 h-10 text-slate-600 mx-auto mb-3" />
        <p className="text-sm text-slate-400">No videos uploaded yet.</p>
        <p className="text-xs text-slate-500 mt-1">Upload a video to get started!</p>
      </div>
    );
  }

  const rawTranscripts = videoDetail?.transcripts || [];
  const filteredTranscripts = rawTranscripts.filter((item) =>
    transcriptSearch ? item.text.toLowerCase().includes(transcriptSearch.toLowerCase()) : true
  );
  const frames = videoDetail?.frames || [];
  const isReady = selectedVideo?.status === 'Completed';

  const handleConfirmDelete = async () => {
    if (!videoToDelete || isDeleting) return;
    setIsDeleting(true);
    setDeleteError('');
    setDeleteSuccess('');
    try {
      await deleteVideo(videoToDelete.id);
      const remaining = videos.filter((v) => v.id !== videoToDelete.id);
      setVideos(remaining);
      if (selectedVideo?.id === videoToDelete.id) {
        const nextVideo = remaining[0] || null;
        setSelectedVideo(nextVideo);
        if (onVideoSelect) {
          onVideoSelect(nextVideo ? nextVideo.id : null);
        }
      }
      setVideoToDelete(null);
      setDeleteSuccess('Video deleted successfully.');
      setTimeout(() => setDeleteSuccess(''), 4000);
      if (onVideoDeleted) {
        onVideoDeleted();
      }
    } catch (err) {
      setDeleteError(err.message || 'Failed to delete video. Please try again.');
      setVideoToDelete(null);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="bg-[#121827] border border-slate-800/80 rounded-2xl overflow-hidden shadow-lg flex flex-col">
      {/* Video Information Header */}
      <div className="px-4 py-3 border-b border-slate-800/80 space-y-2">
        <div className="flex items-center justify-between gap-2.5">
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            <div className="text-purple-400 shrink-0">
              <Clapperboard className="w-4 h-4" />
            </div>
            <h2 className="text-sm font-semibold text-white tracking-wide truncate">
              {selectedVideo?.title || 'Select a Video'}
            </h2>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {isReady && lastSavedTime > 5 && (
              <button
                type="button"
                onClick={() => handleTimeClick(formatDuration(lastSavedTime), lastSavedTime)}
                title={`Resume from ${formatDuration(lastSavedTime)}`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-indigo-300 hover:text-white bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-500/30 transition cursor-pointer"
              >
                <Play className="w-3 h-3 fill-current" />
                <span>Continue ({formatDuration(lastSavedTime)})</span>
              </button>
            )}
            {selectedVideo && (
              <button
                type="button"
                onClick={() => {
                  setDeleteError('');
                  setVideoToDelete(selectedVideo);
                }}
                title="Delete this video"
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium text-red-400 hover:text-red-300 bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 transition cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Delete</span>
              </button>
            )}
          </div>
        </div>

        {/* Metadata & Status Row */}
        {visibility.showProcessingDetails && (
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
          <StatusBadge status={selectedVideo?.status || 'Uploaded'} />

          {typeof selectedVideo?.duration === 'number' && selectedVideo.duration > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-800/70 border border-slate-700/60 text-slate-300 font-mono">
              <Clock className="w-3 h-3 text-slate-400" />
              {formatDuration(selectedVideo.duration)}
            </span>
          )}

          <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border ${
              rawTranscripts.length > 0
                ? 'bg-emerald-500/10 border-emerald-500/25 text-emerald-300'
                : 'bg-slate-800/70 border-slate-700/60 text-slate-400'
            }`}
          >
            {rawTranscripts.length > 0 ? 'Transcript available' : 'Transcript unavailable'}
          </span>

          {frames.length > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-purple-500/10 border border-purple-500/25 text-purple-300 font-mono">
              <Film className="w-3 h-3 text-purple-400" />
              {frames.length} frames
            </span>
          )}

          {isReady && typeof processingDuration === 'number' && processingDuration > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-500/10 border border-emerald-500/25 text-emerald-300 font-mono">
              <CheckCircle2 className="w-3 h-3 text-emerald-400" />
              Processing completed ({formatDuration(processingDuration)})
            </span>
          )}
        </div>
        )}
      </div>

      {/* Delete Success / Error Feedback */}
      {deleteSuccess && (
        <div className="mx-4 mt-3 px-3.5 py-2 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
          <span>{deleteSuccess}</span>
        </div>
      )}
      {deleteError && (
        <div className="mx-4 mt-3 px-3.5 py-2 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 text-red-400" />
          <span>{deleteError}</span>
        </div>
      )}

      {/* Video Player / Placeholder */}
      <div className="relative aspect-video w-full bg-black overflow-hidden group">
        {selectedVideo?.status === 'Processing' ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18] p-6 text-center">
            <Loader2 className="w-8 h-8 text-blue-400 animate-spin" />
            <div className="space-y-1">
              <p className="text-sm font-semibold text-white">Processing video…</p>
              <p className="text-xs text-slate-400">
                {jobStage || 'Extracting transcripts, video frames, OCR, and RAG embeddings'}
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-mono text-blue-300 bg-blue-950/50 border border-blue-800/40 px-2.5 py-1 rounded-full">
                <Clock className="w-3 h-3" />
                Elapsed: {formatDuration(elapsedSeconds)}
              </span>
              {statusError && (
                <span className="text-[11px] text-amber-300 bg-amber-950/50 border border-amber-700/40 px-2.5 py-1 rounded-full">
                  Backend unreachable — retrying…
                </span>
              )}
              {isStuck && (
                <button
                  type="button"
                  onClick={handleRetryProcessing}
                  disabled={retrying}
                  className="text-[11px] text-amber-200 bg-amber-600/30 hover:bg-amber-600/50 border border-amber-500/40 px-2.5 py-1 rounded-full cursor-pointer"
                >
                  {retrying ? 'Retrying…' : 'Taking longer than usual — Retry'}
                </button>
              )}
            </div>
          </div>
        ) : selectedVideo?.status === 'Uploaded' ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18] p-6 text-center">
            <Loader2 className="w-8 h-8 text-amber-400 animate-spin" />
            <div className="space-y-1">
              <p className="text-sm font-semibold text-white">Queued for processing…</p>
              <p className="text-xs text-slate-400">Waiting for background worker</p>
            </div>
            <span className="inline-flex items-center gap-1.5 text-[11px] font-mono text-amber-300 bg-amber-950/50 border border-amber-800/40 px-2.5 py-1 rounded-full">
              <Clock className="w-3 h-3" />
              Queued: {formatDuration(elapsedSeconds)}
            </span>
          </div>
        ) : selectedVideo?.status === 'Failed' ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18] p-6 text-center">
            <AlertCircle className="w-8 h-8 text-red-400" />
            <p className="text-sm text-red-300 font-semibold">Processing failed</p>
            <p className="text-xs text-slate-400 max-w-md">{selectedVideo?.error_message || 'Could not extract transcripts.'}</p>
            <button
              type="button"
              onClick={handleRetryProcessing}
              disabled={retrying}
              className="px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-500 transition cursor-pointer disabled:opacity-50"
            >
              {retrying ? 'Retrying…' : 'Retry Processing'}
            </button>
          </div>
        ) : isReady && (selectedVideo?.mime_type === 'video/youtube' || selectedVideo?.source_url) ? (
          <iframe
            key={`${selectedVideo.id}-${youtubeSeekTime || 0}`}
            src={getYouTubeEmbedUrl(selectedVideo.source_url || selectedVideo.file_path, youtubeSeekTime)}
            title={selectedVideo.title}
            className="w-full h-full border-0"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
          />
        ) : isReady && !videoError ? (
          <video
            ref={videoPlayerRef}
            key={selectedVideo.id}
            className="w-full h-full object-contain"
            controls
            onTimeUpdate={handleTimeUpdate}
            src={getVideoStreamUrl(selectedVideo.id)}
            onError={() => setVideoError(true)}
          />
        ) : (
          <LectureFrameMock />
        )}
      </div>

      {/* Video Selector (if multiple videos) */}
      {videos.length > 1 && (
        <div className="px-4 py-2 border-b border-slate-800/80 flex gap-2 overflow-x-auto">
          {videos.map((v) => (
            <button
              key={v.id}
              type="button"
              onClick={() => setSelectedVideo(v)}
              className={`text-xs px-3 py-1.5 rounded-lg whitespace-nowrap transition cursor-pointer ${
                selectedVideo?.id === v.id
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-800/60 text-slate-400 hover:text-white hover:bg-slate-700'
              }`}
            >
              {v.title}
            </button>
          ))}
        </div>
      )}

      {/* Tabs: Transcript / Frames + Quick Visibility Toolbar */}
      <div className="border-b border-slate-800/80 px-4 flex flex-wrap items-center justify-between gap-2 text-xs font-semibold">
        <div className="flex gap-5">
          {visibility.showTranscript && (
            <button
              onClick={() => setActiveTab('transcript')}
              className={`py-3 border-b-2 transition-all cursor-pointer ${
                activeTab === 'transcript'
                  ? 'border-indigo-500 text-white'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              Transcript ({rawTranscripts.length})
            </button>
          )}
          {visibility.showExtractedFrames && (
            <button
              onClick={() => setActiveTab('frames')}
              className={`py-3 border-b-2 transition-all cursor-pointer ${
                activeTab === 'frames'
                  ? 'border-indigo-500 text-white'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              Video Frames ({frames.length})
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 py-1.5">
          {[
            { key: 'showTranscript', label: 'Transcript' },
            { key: 'showExtractedFrames', label: 'Frames' },
            { key: 'showOcrText', label: 'OCR' }
          ].map((item) => {
            const on = visibility[item.key];
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => toggleVisibility(item.key)}
                title={`${on ? 'Hide' : 'Show'} ${item.label}`}
                aria-pressed={on}
                className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-medium border transition cursor-pointer ${
                  on
                    ? 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30'
                    : 'bg-slate-900 text-slate-500 border-slate-800 hover:text-slate-300'
                }`}
              >
                {on ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab Content: Clickable Transcripts or Visual Frames Gallery */}
      {(visibility.showTranscript || visibility.showExtractedFrames) && (
      <div className="p-4 flex-1 max-h-96 overflow-y-auto space-y-2 scrollbar-thin scrollbar-thumb-slate-800">
        {(activeTab === 'transcript' && visibility.showTranscript) || !visibility.showExtractedFrames ? (
          filteredTranscripts.length > 0 ? (
            filteredTranscripts.map((item, idx) => {
              const timeStr = formatDuration(item.start_time);
              const isPlaying =
                currentPlaybackTime >= item.start_time &&
                currentPlaybackTime < (item.end_time || item.start_time + 15);
              const isSelected = selectedTimestamp === timeStr;

              return (
                <div
                  key={idx}
                  onClick={() => handleTimeClick(timeStr, item.start_time)}
                  className={`group flex items-start gap-3 p-2.5 rounded-xl cursor-pointer transition text-xs leading-relaxed ${
                    isPlaying
                      ? 'bg-indigo-950/50 border border-indigo-500/50 text-white shadow-sm'
                      : isSelected
                      ? 'bg-[#1b233a] border border-blue-500/40 text-slate-100'
                      : 'hover:bg-slate-800/60 text-slate-300'
                  }`}
                >
                  {/* Clickable Timestamp Button (Requirement 8 & 9) */}
                  <div className="flex flex-col items-start gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleTimeClick(timeStr, item.start_time);
                      }}
                      title={`Click to seek video to ${timeStr}`}
                      className={`font-mono text-[11px] px-2 py-1 rounded-md shrink-0 font-medium flex items-center gap-1.5 transition-all shadow-sm ${
                        isPlaying
                          ? 'bg-indigo-600 text-white shadow-indigo-600/30'
                          : isSelected
                          ? 'bg-blue-600 text-white shadow-blue-600/30'
                          : 'bg-blue-950/70 text-blue-400 group-hover:bg-blue-900/60 group-hover:text-blue-300 border border-blue-900/40'
                      }`}
                    >
                      <Play className="w-2.5 h-2.5 fill-current opacity-70 group-hover:opacity-100" />
                      <span>{timeStr}</span>
                    </button>
                    {item.source_type && item.source_type.startsWith('youtube') && (
                      <span className="text-[9px] font-mono text-slate-500 uppercase px-1">
                        {item.source_type === 'youtube_captions' ? 'CC' : 'STT'}
                      </span>
                    )}
                  </div>

                  <p className="flex-1 select-text">{item.text}</p>
                </div>
              );
            })
          ) : (
            <p className="text-xs text-slate-500 text-center py-6">
              {transcriptSearch
                ? `No transcripts match "${transcriptSearch}"`
                : isReady
                ? 'No transcripts available.'
                : 'Transcripts will appear automatically after video processing completes.'}
            </p>
          )
        ) : (
          <VisualFramesGallery
            frames={frames}
            status={selectedVideo?.status || 'Completed'}
            errorMessage={selectedVideo?.error_message}
            currentPlaybackTime={currentPlaybackTime}
            onSeekTimestamp={(sec) => handleTimeClick(formatDuration(sec), sec)}
            showOcrText={visibility.showOcrText}
          />
        )}
      </div>
      )}

      {/* Delete Confirmation Modal */}
      {videoToDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-[#121827] border border-slate-700/80 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-red-500/15 border border-red-500/30 flex items-center justify-center text-red-400 shrink-0">
                <Trash2 className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-white">Delete Video</h3>
                <p className="text-sm text-slate-300 mt-1">
                  Are you sure you want to delete this video?
                </p>
                <p className="text-xs text-slate-400 mt-1 truncate max-w-xs">
                  {videoToDelete.title}
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setVideoToDelete(null)}
                disabled={isDeleting}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 border border-slate-700 transition cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={isDeleting}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-red-600 hover:bg-red-500 transition cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
              >
                {isDeleting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <span>Delete</span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
