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
  EyeOff,
  Sparkles,
  FileText,
  Trophy
} from 'lucide-react';
import VisualFramesGallery from './VisualFramesGallery';
import { usePreferences } from '../../contexts/PreferencesContext';
import {
  fetchVideos,
  fetchVideoDetail,
  fetchVideoStatus,
  retryVideoProcessing,
  getVideoStreamUrl,
  deleteVideo,
  subscribeToDataChanges,
  notifyDataChanged
} from '../../services/api';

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

function getNormalizedVideoStatus(video) {
  return String(video?.status || '').trim().toLowerCase();
}

function isVideoProcessing(video) {
  return ['processing', 'uploaded', 'queued'].includes(getNormalizedVideoStatus(video));
}

function StatusBadge({ status }) {
  const label = String(status || 'Uploaded').toLowerCase();
  const displayStatus = `${label.charAt(0).toUpperCase()}${label.slice(1)}`;
  const styles = {
    Ready: 'bg-[#DCFCE7] text-[#166534] border-[#BBF7D0] dark:bg-emerald-500/20 dark:text-emerald-400 dark:border-emerald-500/30',
    Completed: 'bg-[#DCFCE7] text-[#166534] border-[#BBF7D0] dark:bg-emerald-500/20 dark:text-emerald-400 dark:border-emerald-500/30',
    Processing: 'bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE] dark:bg-blue-500/20 dark:text-blue-400 dark:border-blue-500/30',
    Uploaded: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A] dark:bg-amber-500/20 dark:text-amber-400 dark:border-amber-500/30',
    Failed: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA] dark:bg-red-500/20 dark:text-red-400 dark:border-red-500/30'
  };
  return (
    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${styles[displayStatus] || styles.Uploaded}`}>
      {displayStatus}
    </span>
  );
}

export default function VideoSection({ onSeekTimestamp, seekTimestamp, onVideoSelect, onVideoDeleted, onNavigate, externalVideoId = null, isActive = true }) {
  const [activeTab, setActiveTab] = useState('transcript');
  const [selectedTimestamp, setSelectedTimestamp] = useState(null);
  const [videos, setVideos] = useState([]);
  const [selectedVideo, setSelectedVideo] = useState(null);
  const [videoDetail, setVideoDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [reloadNonce, setReloadNonce] = useState(0);
  const [videoError, setVideoError] = useState(false);
  const [videoRetryKey, setVideoRetryKey] = useState(0);
  const [currentPlaybackTime, setCurrentPlaybackTime] = useState(0);
  const [youtubeSeekTime, setYoutubeSeekTime] = useState(null);
  const [transcriptSearch, setTranscriptSearch] = useState('');
  const [videoToDelete, setVideoToDelete] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteSuccess, setDeleteSuccess] = useState('');
  const [deleteError, setDeleteError] = useState('');
  const [lastSavedTime, setLastSavedTime] = useState(0);
  const [processingDuration, setProcessingDuration] = useState(null);
  const [retrying, setRetrying] = useState(false);
  const { preferences: visibility, updatePreferences } = usePreferences();

  const toggleVisibility = async (key) => {
    try {
      await updatePreferences({ [key]: !visibility[key] });
    } catch {}
  };

  const videoPlayerRef = useRef(null);
  const pendingSeekRef = useRef(null);
  const pendingSeekVideoIdRef = useRef(null);
  const videoTranscriptCountRef = useRef(0);
  const videoFrameCountRef = useRef(0);
  const onVideoSelectRef = useRef(onVideoSelect);

  useEffect(() => {
    onVideoSelectRef.current = onVideoSelect;
  }, [onVideoSelect]);

  useEffect(() => {
    videoTranscriptCountRef.current = Array.isArray(videoDetail?.transcripts)
      ? videoDetail.transcripts.length
      : 0;
    videoFrameCountRef.current = Array.isArray(videoDetail?.frames)
      ? videoDetail.frames.length
      : 0;
  }, [videoDetail]);

  // Load video list
  useEffect(() => {
    if (!isActive) return undefined;
    let cancelled = false;
    let requestId = 0;
    const load = async () => {
      const currentRequestId = ++requestId;
      setLoadError(null);
      try {
        const result = await fetchVideos();
        if (cancelled || currentRequestId !== requestId) return;
        const list = Array.isArray(result) ? result : [];
        setVideos(list);
        setSelectedVideo((current) =>
          list.find((video) => Number(video.id) === Number(current?.id)) ||
          list.find((video) => video.status === 'Completed') ||
          list[0] ||
          null
        );
      } catch (err) {
        if (!cancelled) {
          console.error('Failed to load videos:', err);
          setLoadError(err?.message || 'Failed to load videos. Please try again.');
        }
      } finally {
        if (!cancelled && currentRequestId === requestId) setLoading(false);
      }
    };
    load();
    const unsubscribe = subscribeToDataChanges('videos', load);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [reloadNonce, isActive]);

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
        if (err?.status !== 404) console.error('Failed to load video detail:', err);
      }
    }
    loadDetail();

    return () => {
      cancelled = true;
    };
  }, [selectedVideo?.id]);

  // Poll processing progress and refresh newly extracted frames.
  useEffect(() => {
    if (!isActive || !selectedVideo) {
      setProcessingDuration(null);
      return;
    }

    let cancelled = false;
    let missingVideoHandled = false;
    const handleMissingVideo = async () => {
      if (cancelled || missingVideoHandled) return;
      missingVideoHandled = true;
      try {
        const latestVideos = await fetchVideos();
        if (cancelled) return;
        const remainingVideos = (Array.isArray(latestVideos) ? latestVideos : []).filter(
          (video) => Number(video.id) !== Number(selectedVideo.id)
        );
        const replacement =
          remainingVideos.find((video) => video.status === 'Completed') ||
          remainingVideos[0] ||
          null;
        setVideos(remainingVideos);
        setVideoDetail(null);
        setSelectedVideo(replacement);
        if (!replacement) onVideoSelectRef.current?.(null);
      } catch (refreshError) {
        if (!cancelled) {
          console.error('Failed to refresh videos after a missing status response:', refreshError);
          setVideos((current) =>
            current.filter((video) => Number(video.id) !== Number(selectedVideo.id))
          );
          setVideoDetail(null);
          setSelectedVideo(null);
          onVideoSelectRef.current?.(null);
        }
      }
    };

    const transcriptStatus = String(selectedVideo.transcript_status || 'ready').toLowerCase();
    const framesStatus = String(selectedVideo.frames_status || 'ready').toLowerCase();
    const resourceWorkPending =
      ['pending', 'processing'].includes(transcriptStatus) ||
      ['pending', 'processing'].includes(framesStatus);
    if (!isVideoProcessing(selectedVideo) && !resourceWorkPending) {
      fetchVideoStatus(selectedVideo.id)
        .then((st) => {
          if (cancelled) return;
          if (typeof st.elapsed_seconds === 'number' && st.elapsed_seconds > 0) {
            setProcessingDuration(st.elapsed_seconds);
          } else {
            setProcessingDuration(null);
          }
        })
        .catch((statusError) => {
          if (statusError?.status === 404) return handleMissingVideo();
          if (!cancelled) console.error('Failed to fetch video status:', statusError);
        });
      return () => {
        cancelled = true;
      };
    }

    setProcessingDuration(null);

    let refreshingFrameDetails = false;
    let statusPollErrorLogged = false;
    const pollStatus = async () => {
      try {
        const st = await fetchVideoStatus(selectedVideo.id);
        if (cancelled) return;
        statusPollErrorLogged = false;
        const apiVideoStatus = String(st.video_status || st.status || '').toLowerCase();
        const nextVideoStatus =
          apiVideoStatus === 'ready' || apiVideoStatus === 'completed'
            ? 'Completed'
            : apiVideoStatus === 'failed'
            ? 'Failed'
            : apiVideoStatus === 'processing'
            ? 'Processing'
            : apiVideoStatus === 'uploaded' || apiVideoStatus === 'queued'
            ? 'Uploaded'
            : selectedVideo.status;
        const nextTranscriptStatus = String(
          st.transcript_status || selectedVideo.transcript_status || 'pending'
        ).toLowerCase();
        const nextFramesStatus = String(
          st.frames_status || selectedVideo.frames_status || 'pending'
        ).toLowerCase();
        const nextError = st.error_message || selectedVideo.error_message;
        const nextTranscriptError = st.transcript_error || null;
        const nextFramesError = st.frames_error || null;
        const nextFrameInterval = st.frame_interval || selectedVideo.frame_interval;
        const resourceStateChanged =
          nextVideoStatus !== selectedVideo.status ||
          nextTranscriptStatus !== transcriptStatus ||
          nextFramesStatus !== framesStatus;
        const metadataChanged =
          resourceStateChanged ||
          nextError !== selectedVideo.error_message ||
          nextTranscriptError !== (selectedVideo.transcript_error || null) ||
          nextFramesError !== (selectedVideo.frames_error || null) ||
          nextFrameInterval !== selectedVideo.frame_interval;

        if (metadataChanged) {
          setSelectedVideo((current) =>
            current && Number(current.id) === Number(selectedVideo.id)
              ? {
                  ...current,
                  status: nextVideoStatus,
                  transcript_status: nextTranscriptStatus,
                  transcript_error: nextTranscriptError,
                  frames_status: nextFramesStatus,
                  frames_error: nextFramesError,
                  error_message: nextError,
                  frame_interval: nextFrameInterval
                }
              : current
          );
          if (resourceStateChanged) {
            notifyDataChanged('video-status', {
              videoId: selectedVideo.id,
              status: nextVideoStatus,
              transcript_status: nextTranscriptStatus,
              frames_status: nextFramesStatus
            });
          }
          setVideos((current) =>
            current.map((video) =>
              Number(video.id) === Number(selectedVideo.id)
                ? {
                    ...video,
                    status: nextVideoStatus,
                    transcript_status: nextTranscriptStatus,
                    frames_status: nextFramesStatus
                  }
                : video
            )
          );
        }
        const frameCountChanged =
          Number(st.frames_extracted || 0) !== videoFrameCountRef.current;
        const transcriptCountChanged =
          Number(st.transcripts_extracted || 0) !== videoTranscriptCountRef.current;
        if (
          !refreshingFrameDetails &&
          (resourceStateChanged || transcriptCountChanged || frameCountChanged)
        ) {
          refreshingFrameDetails = true;
          try {
            const detail = await fetchVideoDetail(selectedVideo.id);
            if (!cancelled) setVideoDetail(detail);
          } finally {
            refreshingFrameDetails = false;
          }
        }
      } catch (statusError) {
        if (cancelled) return;
        if (statusError?.status === 404) {
          await handleMissingVideo();
        } else if (!statusPollErrorLogged) {
          console.error('Video processing status check failed:', statusError);
          statusPollErrorLogged = true;
        }
      }
    };
    pollStatus();
    const pollTimer = setInterval(pollStatus, 2500);

    return () => {
      cancelled = true;
      clearInterval(pollTimer);
    };
  }, [
    isActive,
    selectedVideo?.id,
    selectedVideo?.status,
    selectedVideo?.created_at,
    selectedVideo?.transcript_status,
    selectedVideo?.frames_status
  ]);

  const handleRetryProcessing = async () => {
    if (!selectedVideo || retrying) return;
    setRetrying(true);
    setDeleteError('');
    try {
      const result = await retryVideoProcessing(
        selectedVideo.id,
        Number(visibility.frameInterval) || 10
      );
      setSelectedVideo((prev) =>
        prev
          ? {
              ...prev,
              status: result.status === 'Uploaded' ? 'Uploaded' : prev.status,
              frames_status: result.frames_status || prev.frames_status,
              frames_error: null,
              frame_interval: result.frame_interval || prev.frame_interval,
              error_message: null
            }
          : prev
      );
    } catch (err) {
      setDeleteError(err.message || 'Failed to retry processing.');
    } finally {
      setRetrying(false);
    }
  };

  // Handle seeking triggered from outside (e.g. AI evidence, study notes)
  useEffect(() => {
    const targetSeconds =
      typeof seekTimestamp === 'number'
        ? seekTimestamp
        : seekTimestamp && typeof seekTimestamp.seconds === 'number'
        ? seekTimestamp.seconds
        : null;
    const targetVideoId =
      seekTimestamp && typeof seekTimestamp === 'object' && seekTimestamp.videoId != null
        ? Number(seekTimestamp.videoId)
        : null;

    if (targetSeconds !== null && Number.isFinite(targetSeconds) && targetSeconds >= 0) {
      setYoutubeSeekTime(targetSeconds);
      setSelectedTimestamp(formatDuration(targetSeconds));
      if (
        targetVideoId !== null &&
        Number.isFinite(targetVideoId) &&
        Number(selectedVideo?.id) !== targetVideoId
      ) {
        pendingSeekRef.current = targetSeconds;
        pendingSeekVideoIdRef.current = targetVideoId;
        return;
      }
      if (videoPlayerRef.current && videoPlayerRef.current.readyState >= 1) {
        videoPlayerRef.current.currentTime = targetSeconds;
        videoPlayerRef.current.play().catch(() => {});
        pendingSeekRef.current = null;
        pendingSeekVideoIdRef.current = null;
      } else {
        pendingSeekRef.current = targetSeconds;
        pendingSeekVideoIdRef.current =
          targetVideoId !== null && Number.isFinite(targetVideoId) ? targetVideoId : null;
      }
    }
  }, [seekTimestamp, selectedVideo?.id]);

  const handleVideoLoadedMetadata = () => {
    if (pendingSeekRef.current !== null && videoPlayerRef.current) {
      if (
        pendingSeekVideoIdRef.current !== null &&
        Number(selectedVideo?.id) !== pendingSeekVideoIdRef.current
      ) {
        return;
      }
      videoPlayerRef.current.currentTime = pendingSeekRef.current;
      videoPlayerRef.current.play().catch(() => {});
      pendingSeekRef.current = null;
      pendingSeekVideoIdRef.current = null;
    }
  };

  const handleTimeClick = (timeStr, seconds) => {
    setSelectedTimestamp(timeStr);
    if (videoPlayerRef.current) {
      videoPlayerRef.current.currentTime = seconds;
      videoPlayerRef.current.play().catch(() => {});
    }
    setYoutubeSeekTime(seconds);
    if (onSeekTimestamp) {
      onSeekTimestamp(seconds, selectedVideo?.id);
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
      <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800/80 rounded-2xl p-10 flex items-center justify-center shadow-sm dark:shadow-lg">
        <Loader2 className="w-6 h-6 text-[#64748B] dark:text-slate-400 animate-spin" />
      </div>
    );
  }

  if (loadError && videos.length === 0) {
    return (
      <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800/80 rounded-2xl p-10 text-center shadow-sm dark:shadow-lg space-y-3">
        <Film className="w-9 h-9 text-[#64748B] dark:text-slate-500 mx-auto" />
        <p className="text-sm font-medium text-[#172033] dark:text-slate-200">
          Unable to load videos right now.
        </p>
        <button
          type="button"
          onClick={() => {
            setLoading(true);
            setLoadError(null);
            setReloadNonce((n) => n + 1);
          }}
          className="px-4 py-2 rounded-xl text-xs font-semibold text-[#172033] dark:text-slate-200 bg-[#F1F5F9] dark:bg-slate-800 hover:bg-[#E2E8F0] dark:hover:bg-slate-700 border border-[#CBD5E1] dark:border-slate-700 transition cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  if (videos.length === 0) {
    return (
      <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800/80 rounded-2xl p-10 text-center shadow-sm dark:shadow-lg">
        <Film className="w-10 h-10 text-[#64748B] dark:text-slate-600 mx-auto mb-3" />
        <p className="text-sm font-medium text-[#172033] dark:text-slate-400">No videos uploaded yet.</p>
        <p className="text-xs text-[#64748B] dark:text-slate-500 mt-1">Upload a video to get started!</p>
      </div>
    );
  }

  const rawTranscripts = videoDetail?.transcripts || [];
  const filteredTranscripts = rawTranscripts.filter((item) =>
    transcriptSearch ? item.text.toLowerCase().includes(transcriptSearch.toLowerCase()) : true
  );
  const frames = videoDetail?.frames || [];
  const normalizedStatus = getNormalizedVideoStatus(selectedVideo);
  const isReady = normalizedStatus === 'completed';
  const isFailed = normalizedStatus === 'failed';
  const isProcessing = isVideoProcessing(selectedVideo);
  const transcriptStatus = String(selectedVideo?.transcript_status || 'ready').toLowerCase();
  const framesStatus = String(selectedVideo?.frames_status || 'ready').toLowerCase();
  const transcriptCountLabel =
    rawTranscripts.length === 0 && ['pending', 'processing'].includes(transcriptStatus)
      ? 'Processing…'
      : rawTranscripts.length === 0 && transcriptStatus === 'failed'
      ? 'Unavailable'
      : rawTranscripts.length;
  const frameCountLabel =
    frames.length === 0 && ['pending', 'processing'].includes(framesStatus)
      ? 'Processing…'
      : frames.length === 0 && framesStatus === 'failed'
      ? 'Unavailable'
      : frames.length;
  const isYouTubeVideo =
    selectedVideo?.mime_type === 'video/youtube' || Boolean(selectedVideo?.source_url);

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
    <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800/80 rounded-2xl overflow-hidden shadow-sm dark:shadow-lg flex flex-col">
      {/* Video Information Header */}
      <div className="px-4 py-3 border-b border-[#E2E8F0] dark:border-slate-800/80 space-y-2">
        <div className="flex items-center justify-between gap-2.5">
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            <div className="text-[#7C3AED] dark:text-purple-400 shrink-0">
              <Clapperboard className="w-4 h-4" />
            </div>
            <h2 className="text-sm font-semibold text-[#172033] dark:text-white tracking-wide truncate">
              {selectedVideo?.title || 'Select a Video'}
            </h2>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {isReady && lastSavedTime > 5 && (
              <button
                type="button"
                onClick={() => handleTimeClick(formatDuration(lastSavedTime), lastSavedTime)}
                title={`Resume from ${formatDuration(lastSavedTime)}`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-[#3730A3] dark:text-indigo-300 hover:text-[#1E1B4B] dark:hover:text-white bg-[#EEF2FF] dark:bg-indigo-500/15 hover:bg-[#E0E7FF] dark:hover:bg-indigo-500/25 border border-[#C7D2FE] dark:border-indigo-500/30 transition cursor-pointer"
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
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium text-[#B91C1C] dark:text-red-400 hover:text-[#991B1B] dark:hover:text-red-300 bg-[#FEF2F2] dark:bg-red-500/10 hover:bg-[#FEE2E2] dark:hover:bg-red-500/20 border border-[#FECACA] dark:border-red-500/20 transition cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Delete</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Delete Success / Error Feedback */}
      {deleteSuccess && (
        <div className="mx-4 mt-3 px-3.5 py-2 rounded-xl bg-[#ECFDF5] dark:bg-emerald-500/10 border border-[#A7F3D0] dark:border-emerald-500/30 text-[#047857] dark:text-emerald-300 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0 text-[#059669] dark:text-emerald-400" />
          <span>{deleteSuccess}</span>
        </div>
      )}
      {deleteError && (
        <div className="mx-4 mt-3 px-3.5 py-2 rounded-xl bg-[#FEF2F2] dark:bg-red-500/10 border border-[#FECACA] dark:border-red-500/30 text-[#B91C1C] dark:text-red-300 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 text-[#DC2626] dark:text-red-400" />
          <span>{deleteError}</span>
        </div>
      )}
      {isFailed && (
        <div
          role="alert"
          className="mx-4 mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300"
        >
          <div className="flex min-w-0 items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span className="min-w-0 break-words">
              Processing failed{selectedVideo?.error_message ? `: ${selectedVideo.error_message}` : '.'}
            </span>
          </div>
          <button
            type="button"
            onClick={handleRetryProcessing}
            disabled={retrying}
            className="inline-flex min-h-8 shrink-0 items-center justify-center rounded-lg bg-red-600 px-3 py-1.5 font-semibold text-white transition hover:bg-red-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {retrying ? 'Retrying…' : 'Retry processing'}
          </button>
        </div>
      )}

      {/* Video Player / Placeholder */}
      <div
        className={`relative aspect-video w-full bg-black overflow-hidden group ${
          isProcessing ? 'min-h-[240px] sm:min-h-0' : ''
        }`}
      >
        {isProcessing ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18] p-4 text-center">
            <Loader2
              className="h-8 w-8 animate-spin text-blue-400"
              role="status"
              aria-label="Processing video"
            />
          </div>
        ) : isYouTubeVideo ? (
          <iframe
            key={`${selectedVideo.id}-${youtubeSeekTime || 0}`}
            src={getYouTubeEmbedUrl(selectedVideo.source_url || selectedVideo.file_path, youtubeSeekTime)}
            title={selectedVideo.title}
            className="w-full h-full border-0"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
          />
        ) : selectedVideo && !videoError ? (
          <video
            ref={videoPlayerRef}
            key={`${selectedVideo.id}-${videoRetryKey}`}
            className="w-full h-full object-contain"
            controls
            onLoadedMetadata={handleVideoLoadedMetadata}
            onCanPlay={() => setVideoError(false)}
            onTimeUpdate={handleTimeUpdate}
            src={getVideoStreamUrl(selectedVideo.id)}
            onError={() => setVideoError(true)}
          />
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18] p-6 text-center">
            <AlertCircle className="h-8 w-8 text-slate-500" />
            <p className="text-sm font-semibold text-slate-200">Video unavailable</p>
            <p className="max-w-md text-xs text-slate-400">
              The transcript and extracted frames are still available below.
            </p>
            <button
              type="button"
              onClick={() => {
                setVideoError(false);
                setVideoRetryKey((key) => key + 1);
              }}
              className="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
            >
              Try again
            </button>
          </div>
        )}
      </div>

      {/* Quick Learning Actions (AI Assistant, Notes, Quiz) */}
      {selectedVideo && onNavigate && (
        <div className="px-4 py-2.5 border-b border-[#E2E8F0] dark:border-slate-800/80 grid grid-cols-3 gap-2 bg-[#F8FAFC] dark:bg-[#0d121f]/60">
          <button
            type="button"
            onClick={() => onNavigate('assistant', selectedVideo.id)}
            className="flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl bg-[#EEF2FF] dark:bg-indigo-600/15 hover:bg-[#E0E7FF] dark:hover:bg-indigo-600/25 border border-[#C7D2FE] dark:border-indigo-500/30 text-[#3730A3] dark:text-indigo-300 text-xs font-semibold transition cursor-pointer min-h-[40px]"
          >
            <Sparkles className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">AI Assistant</span>
          </button>
          <button
            type="button"
            onClick={() => onNavigate('notes', selectedVideo.id)}
            className="flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl bg-[#ECFDF5] dark:bg-emerald-600/15 hover:bg-[#D1FAE5] dark:hover:bg-emerald-600/25 border border-[#A7F3D0] dark:border-emerald-500/30 text-[#047857] dark:text-emerald-300 text-xs font-semibold transition cursor-pointer min-h-[40px]"
          >
            <FileText className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Notes</span>
          </button>
          <button
            type="button"
            onClick={() => onNavigate('quiz', selectedVideo.id)}
            className="flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl bg-[#FFFBEB] dark:bg-amber-600/15 hover:bg-[#FEF3C7] dark:hover:bg-amber-600/25 border border-[#FDE68A] dark:border-amber-500/30 text-[#B45309] dark:text-amber-300 text-xs font-semibold transition cursor-pointer min-h-[40px]"
          >
            <Trophy className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Quiz</span>
          </button>
        </div>
      )}

      {/* Video Selector (if multiple videos) */}
      {videos.length > 1 && (
        <div className="px-4 py-2 border-b border-[#E2E8F0] dark:border-slate-800/80 flex gap-2 overflow-x-auto bg-white dark:bg-transparent">
          {videos.map((v) => (
            <button
              key={v.id}
              type="button"
              onClick={() => setSelectedVideo(v)}
              className={`text-xs px-3 py-1.5 rounded-lg whitespace-nowrap transition cursor-pointer font-medium ${
                selectedVideo?.id === v.id
                  ? 'bg-[#2563EB] dark:bg-indigo-600 text-white shadow-sm'
                  : 'bg-[#F1F5F9] dark:bg-slate-800/60 text-[#475569] dark:text-slate-400 hover:text-[#172033] dark:hover:text-white hover:bg-[#E2E8F0] dark:hover:bg-slate-700'
              }`}
            >
              {v.title}
            </button>
          ))}
        </div>
      )}

      {/* Tabs: Transcript / Frames + Quick Visibility Toolbar */}
      <div className="border-b border-[#E2E8F0] dark:border-slate-800/80 px-4 flex flex-wrap items-center justify-between gap-2 text-xs font-semibold">
        <div className="flex gap-5">
          {visibility.showTranscript && (
            <button
              onClick={() => setActiveTab('transcript')}
              className={`py-3 border-b-2 transition-all cursor-pointer ${
                activeTab === 'transcript'
                  ? 'border-[#2563EB] dark:border-indigo-500 text-[#172033] dark:text-white'
                  : 'border-transparent text-[#64748B] dark:text-slate-400 hover:text-[#172033] dark:hover:text-slate-200'
              }`}
            >
              Transcript ({transcriptCountLabel})
            </button>
          )}
          {visibility.showExtractedFrames && (
            <button
              onClick={() => setActiveTab('frames')}
              className={`py-3 border-b-2 transition-all cursor-pointer ${
                activeTab === 'frames'
                  ? 'border-[#2563EB] dark:border-indigo-500 text-[#172033] dark:text-white'
                  : 'border-transparent text-[#64748B] dark:text-slate-400 hover:text-[#172033] dark:hover:text-slate-200'
              }`}
            >
              Video Frames ({frameCountLabel})
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 py-1.5">
          {[
            { key: 'showTranscript', label: 'Transcript' },
            { key: 'showExtractedFrames', label: 'Frames' }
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
                    ? 'bg-[#EEF2FF] dark:bg-indigo-500/15 text-[#3730A3] dark:text-indigo-300 border-[#C7D2FE] dark:border-indigo-500/30'
                    : 'bg-[#F8FAFC] dark:bg-slate-900 text-[#64748B] dark:text-slate-500 border-[#E2E8F0] dark:border-slate-800 hover:text-[#172033] dark:hover:text-slate-300'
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
      <div className="p-4 flex-1 max-h-96 overflow-y-auto space-y-2 scrollbar-thin scrollbar-thumb-slate-300 dark:scrollbar-thumb-slate-800">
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
                      ? 'bg-[#EEF2FF] dark:bg-indigo-950/50 border border-[#C7D2FE] dark:border-indigo-500/50 text-[#172033] dark:text-white shadow-sm'
                      : isSelected
                      ? 'bg-[#EFF6FF] dark:bg-[#1b233a] border border-[#BFDBFE] dark:border-blue-500/40 text-[#172033] dark:text-slate-100'
                      : 'hover:bg-[#F8FAFC] dark:hover:bg-slate-800/60 text-[#475569] dark:text-slate-300'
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
                          ? 'bg-[#2563EB] dark:bg-indigo-600 text-white shadow-blue-600/20 dark:shadow-indigo-600/30'
                          : isSelected
                          ? 'bg-[#2563EB] dark:bg-blue-600 text-white shadow-blue-600/20 dark:shadow-blue-600/30'
                          : 'bg-[#EFF6FF] dark:bg-blue-950/70 text-[#1D4ED8] dark:text-blue-400 group-hover:bg-[#DBEAFE] dark:group-hover:bg-blue-900/60 group-hover:text-[#1E40AF] dark:group-hover:text-blue-300 border border-[#BFDBFE] dark:border-blue-900/40'
                      }`}
                    >
                      <Play className="w-2.5 h-2.5 fill-current opacity-80 group-hover:opacity-100" />
                      <span>{timeStr}</span>
                    </button>
                    {item.source_type && item.source_type.startsWith('youtube') && (
                      <span className="text-[9px] font-mono text-[#64748B] dark:text-slate-500 uppercase px-1">
                        {item.source_type === 'youtube_captions' ? 'CC' : 'STT'}
                      </span>
                    )}
                  </div>

                  <p className="flex-1 select-text text-[#172033] dark:text-slate-200">{item.text}</p>
                </div>
              );
            })
          ) : (
            <p className="text-xs text-[#64748B] dark:text-slate-500 text-center py-6">
              {transcriptSearch
                ? `No transcripts match "${transcriptSearch}"`
                : transcriptStatus === 'pending' || transcriptStatus === 'processing'
                ? 'Transcript processing...'
                : transcriptStatus === 'failed'
                ? selectedVideo?.transcript_error || 'Transcript processing failed.'
                : 'No transcript available.'}
            </p>
          )
        ) : (
          <VisualFramesGallery
            frames={frames}
            status={framesStatus}
            errorMessage={selectedVideo?.frames_error || selectedVideo?.error_message}
            canReextract={
              isReady &&
              !['pending', 'processing'].includes(transcriptStatus)
            }
            currentPlaybackTime={currentPlaybackTime}
            onSeekTimestamp={(sec) => handleTimeClick(formatDuration(sec), sec)}
            onRetry={handleRetryProcessing}
            retrying={retrying}
            showOcrText={false}
          />
        )}
      </div>
      )}

      {/* Delete Confirmation Modal */}
      {videoToDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 dark:bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-700/80 rounded-2xl max-w-md w-full p-6 shadow-xl dark:shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-[#FEF2F2] dark:bg-red-500/15 border border-[#FECACA] dark:border-red-500/30 flex items-center justify-center text-[#DC2626] dark:text-red-400 shrink-0">
                <Trash2 className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-[#172033] dark:text-white">Delete Video</h3>
                <p className="text-sm text-[#475569] dark:text-slate-300 mt-1">
                  Are you sure you want to delete this video?
                </p>
                <p className="text-xs text-[#64748B] dark:text-slate-400 mt-1 truncate max-w-xs">
                  {videoToDelete.title}
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setVideoToDelete(null)}
                disabled={isDeleting}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-[#475569] dark:text-slate-300 hover:text-[#172033] dark:hover:text-white bg-[#F8FAFC] dark:bg-slate-800 hover:bg-[#F1F5F9] dark:hover:bg-slate-700 border border-[#CBD5E1] dark:border-slate-700 transition cursor-pointer disabled:opacity-50"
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
