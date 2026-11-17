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
  Youtube
} from 'lucide-react';
import LectureFrameMock from './LectureFrameMock';
import { fetchVideos, fetchVideoDetail, getVideoStreamUrl } from '../../services/api';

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
  if (typeof seconds !== 'number' || isNaN(seconds)) return '00:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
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

export default function VideoSection({ onSeekTimestamp, seekTimestamp, onVideoSelect }) {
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

  // Load detail when selected video changes
  useEffect(() => {
    setVideoError(false);
    if (!selectedVideo) {
      setVideoDetail(null);
      return;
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
      setCurrentPlaybackTime(videoPlayerRef.current.currentTime);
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

  return (
    <div className="bg-[#121827] border border-slate-800/80 rounded-2xl overflow-hidden shadow-lg flex flex-col">
      {/* Video Title Bar */}
      <div className="px-4 py-3 border-b border-slate-800/80 flex items-center gap-2.5">
        <div className="text-purple-400">
          <Clapperboard className="w-4 h-4" />
        </div>
        <h2 className="text-sm font-semibold text-white tracking-wide flex-1 truncate">
          {selectedVideo?.title || 'Select a Video'}
        </h2>
        <StatusBadge status={selectedVideo?.status || 'Uploaded'} />
      </div>

      {/* Video Player / Placeholder */}
      <div className="relative aspect-video w-full bg-black overflow-hidden group">
        {selectedVideo?.status === 'Processing' ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18]">
            <Loader2 className="w-8 h-8 text-blue-400 animate-spin" />
            <p className="text-sm text-slate-400">Processing video...</p>
            <p className="text-xs text-slate-500">Extracting speech-to-text transcripts & frames</p>
          </div>
        ) : selectedVideo?.status === 'Uploaded' ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18]">
            <Loader2 className="w-8 h-8 text-amber-400 animate-spin" />
            <p className="text-sm text-slate-400">Pending transcription...</p>
            <p className="text-xs text-slate-500">Waiting for background worker</p>
          </div>
        ) : selectedVideo?.status === 'Failed' ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 bg-[#0a0e18] p-6 text-center">
            <AlertCircle className="w-8 h-8 text-red-400" />
            <p className="text-sm text-red-300 font-semibold">Processing failed</p>
            <p className="text-xs text-slate-400 max-w-md">{selectedVideo?.error_message || 'Could not extract transcripts.'}</p>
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
              onClick={() => setSelectedVideo(v)}
              className={`text-xs px-3 py-1.5 rounded-lg whitespace-nowrap transition ${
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

      {/* Tabs: Transcript / Frames */}
      <div className="border-b border-slate-800/80 px-4 flex items-center justify-between text-xs font-semibold">
        <div className="flex gap-6">
          <button
            onClick={() => setActiveTab('transcript')}
            className={`py-3 border-b-2 transition-all ${
              activeTab === 'transcript'
                ? 'border-indigo-500 text-white'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            Transcript ({rawTranscripts.length})
          </button>
          <button
            onClick={() => setActiveTab('frames')}
            className={`py-3 border-b-2 transition-all ${
              activeTab === 'frames'
                ? 'border-indigo-500 text-white'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            Video Frames ({frames.length})
          </button>
        </div>

        {activeTab === 'transcript' && rawTranscripts.length > 0 && (
          <div className="relative">
            <Search className="w-3 h-3 text-slate-500 absolute left-2 top-2" />
            <input
              type="text"
              value={transcriptSearch}
              onChange={(e) => setTranscriptSearch(e.target.value)}
              placeholder="Search transcript..."
              className="bg-slate-900 border border-slate-800 text-[11px] text-white rounded-lg pl-6 pr-2 py-1 w-36 focus:w-48 focus:border-indigo-500 transition-all outline-none"
            />
          </div>
        )}
      </div>

      {/* Tab Content: Clickable Transcripts with Player Seeking */}
      <div className="p-4 flex-1 max-h-56 overflow-y-auto space-y-2 scrollbar-thin scrollbar-thumb-slate-800">
        {activeTab === 'transcript' ? (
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
        ) : selectedVideo?.status === 'Processing' || selectedVideo?.status === 'Uploaded' ? (
          <div className="flex flex-col items-center justify-center py-10 gap-2 text-slate-400">
            <Loader2 className="w-5 h-5 text-indigo-400 animate-spin" />
            <p className="text-xs">Extracting lecture video frames (1 every 30s)...</p>
          </div>
        ) : selectedVideo?.status === 'Failed' ? (
          <div className="flex flex-col items-center justify-center py-8 gap-2 text-red-400 text-center">
            <AlertCircle className="w-6 h-6" />
            <p className="text-xs font-semibold">Frame extraction failed</p>
            <p className="text-[11px] text-slate-400">{selectedVideo.error_message || 'Could not process video frames.'}</p>
          </div>
        ) : frames.length > 0 ? (
          <div className="space-y-2">
            <div className="text-[11px] text-slate-400 flex items-center justify-between px-1">
              <span>{frames.length} frames extracted (every 30s)</span>
              <span className="text-[10px] text-slate-500">Click any frame to jump to timestamp</span>
            </div>
            <div className="grid grid-cols-2 gap-3 py-1">
              {frames.map((frame) => {
                const isCurrent =
                  currentPlaybackTime >= frame.timestamp &&
                  currentPlaybackTime < frame.timestamp + 30;
                return (
                  <div
                    key={frame.id}
                    onClick={() => handleTimeClick(frame.timestamp_formatted, frame.timestamp)}
                    className={`group relative border rounded-xl overflow-hidden bg-black/50 p-1.5 cursor-pointer transition shadow-sm ${
                      isCurrent
                        ? 'border-indigo-500 ring-2 ring-indigo-500/30'
                        : 'border-slate-800 hover:border-indigo-500/70 hover:bg-slate-900/60'
                    }`}
                  >
                    <div className="relative aspect-video w-full rounded-lg overflow-hidden bg-slate-900">
                      <img
                        src={frame.image_url || `/api/videos/${frame.video_id}/frames/${frame.id}/image`}
                        alt={`Frame at ${frame.timestamp_formatted}`}
                        className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                        loading="lazy"
                        onError={(e) => {
                          e.target.onerror = null;
                          e.target.style.display = 'none';
                        }}
                      />
                      <div className="absolute inset-0 bg-black/20 group-hover:bg-transparent transition-colors" />
                      <div className="absolute top-1.5 right-1.5 bg-black/70 backdrop-blur-sm px-1.5 py-0.5 rounded text-[10px] font-mono text-white flex items-center gap-1 shadow">
                        <Play className="w-2 h-2 fill-current text-indigo-400" />
                        <span>{frame.timestamp_formatted}</span>
                      </div>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-slate-300 px-1 mt-1.5">
                      <div className="flex items-center gap-1">
                        <Clock className="w-3 h-3 text-indigo-400" />
                        <span className="font-mono">{frame.timestamp_formatted}</span>
                      </div>
                      <span className="text-[10px] text-slate-500 font-mono">Frame #{frame.frame_index}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-500 text-center py-6">
            {isReady ? 'No visual frames available for this video.' : 'Frames will appear after processing completes.'}
          </p>
        )}
      </div>
    </div>
  );
}
