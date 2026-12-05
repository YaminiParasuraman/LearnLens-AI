import React, { useState, useEffect } from 'react';
import {
  Youtube,
  Link2,
  CheckCircle,
  AlertCircle,
  Loader2,
  Play,
  Film,
  Clock,
  Sliders,
  Image as ImageIcon,
  FileText,
  Sparkles,
  Info
} from 'lucide-react';
import { addYouTubeVideo, fetchVideoStatus } from '../services/api';
import { usePreferences } from '../contexts/PreferencesContext';

const YOUTUBE_URL_REGEX = /^(https?:\/\/)?(www\.)?(youtube\.com\/(watch\?v=|embed\/|v\/|shorts\/)|youtu\.be\/)[a-zA-Z0-9_-]{11}/;

function isActiveProcessingStatus(status) {
  return ['uploaded', 'queued', 'processing'].includes(String(status || '').toLowerCase());
}

export default function YouTubePage({ onVideoAdded }) {
  const { preferences } = usePreferences();
  const [url, setUrl] = useState('');
  const [title, setTitle] = useState('');
  const [interval, setFrameInterval] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [processingStatus, setProcessingStatus] = useState(null);
  const intervalValue = interval ?? String(preferences.frameInterval || '10');
  const rangeInterval = Math.min(120, Math.max(1, Number(intervalValue) || 1));
  const statusValue = String(processingStatus?.status || result?.video?.status || '').toLowerCase();
  const statusLabel = statusValue ? `${statusValue[0].toUpperCase()}${statusValue.slice(1)}` : 'Unknown';

  const updateFrameInterval = (value) => {
    setFrameInterval(String(value));
    if (error) setError(null);
  };

  useEffect(() => {
    let timer;
    let statusPollErrorLogged = false;
    if (result?.video?.id && isActiveProcessingStatus(processingStatus?.status)) {
      timer = window.setInterval(async () => {
        try {
          const statusData = await fetchVideoStatus(result.video.id);
          setProcessingStatus(statusData);
          statusPollErrorLogged = false;
        } catch (e) {
          if (e?.status === 404) {
            setProcessingStatus((current) => ({ ...current, status: 'failed' }));
            setError('This video is no longer available in your library. Refresh the page before trying again.');
          } else if (!statusPollErrorLogged) {
            console.error('Status poll failed:', e);
            statusPollErrorLogged = true;
          }
        }
      }, 2500);
    }
    return () => {
      if (timer) window.clearInterval(timer);
    };
  }, [result, processingStatus?.status]);

  const isUrlValid = url.trim().length > 0 && YOUTUBE_URL_REGEX.test(url.trim());

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!url.trim()) {
      setError('Please enter a YouTube video URL.');
      return;
    }
    if (!YOUTUBE_URL_REGEX.test(url.trim())) {
      setError('Please enter a valid YouTube URL (e.g., https://www.youtube.com/watch?v=...).');
      return;
    }
    const intervalSeconds = Number(intervalValue);
    if (!Number.isInteger(intervalSeconds) || intervalSeconds < 1 || intervalSeconds > 120) {
      setError('Frame extraction interval must be a whole number between 1 and 120 seconds.');
      return;
    }

    setSubmitting(true);
    setError(null);
    setResult(null);
    setProcessingStatus(null);

    try {
      const video = await addYouTubeVideo({
        url: url.trim(),
        title: title.trim() || undefined,
        frame_interval: intervalSeconds
      });
      setResult({
        success: true,
        message: `"${video.title}" registered successfully!`,
        video
      });
      setProcessingStatus({
        status: video.status,
        frames_extracted: 0
      });
      setUrl('');
      setTitle('');
      if (onVideoAdded) onVideoAdded(video);
    } catch (err) {
      setError(err.message || 'Failed to add YouTube video.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="p-4 md:p-6 max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start gap-3">
        <div className="w-10 h-10 rounded-xl bg-red-600/15 border border-red-500/30 flex items-center justify-center text-red-400 shrink-0 mt-0.5">
          <Youtube className="w-5 h-5" />
        </div>
        <div>
          <h2 className="text-xl font-bold text-white tracking-tight">Add YouTube Lecture</h2>
          <p className="text-sm text-slate-400 mt-1">
            Transform YouTube lectures into searchable learning material with transcripts, visual frames and AI-powered insights.
          </p>
        </div>
      </div>

      {/* Form Card */}
      <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-5 md:p-6 shadow-xl space-y-5">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="youtube-frame-interval" className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
              <Link2 className="w-3.5 h-3.5 text-indigo-400" />
              YouTube Video URL <span className="text-red-400">*</span>
            </label>
            <input
              type="url"
              value={url}
              onChange={(e) => {
                setUrl(e.target.value);
                if (error) setError(null);
              }}
              placeholder="Paste your YouTube lecture URL here..."
              className="w-full bg-[#151c30] border border-slate-700/80 text-slate-100 text-xs rounded-xl px-3.5 py-2.5 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30 transition placeholder-slate-500"
              required
            />
            {url.trim() && !isUrlValid && (
              <p className="text-[11px] text-amber-400 mt-1.5">
                Enter a valid YouTube link (youtube.com/watch?v=..., youtu.be/..., or youtube.com/shorts/...).
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Film className="w-3.5 h-3.5 text-purple-400" />
                <span>Custom Lecture Title</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 font-normal">
                  Optional
                </span>
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Enter a lecture title or leave blank to use the video title"
                className="w-full bg-[#151c30] border border-slate-700/80 text-slate-100 text-xs rounded-xl px-3.5 py-2.5 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30 transition placeholder-slate-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Sliders className="w-3.5 h-3.5 text-cyan-400" />
                Frame Extraction Interval
              </label>
              <div className="space-y-2.5">
                <div className="relative">
                  <input
                    id="youtube-frame-interval"
                    type="number"
                    min="1"
                    max="120"
                    step="1"
                    inputMode="numeric"
                    value={intervalValue}
                    onChange={(e) => updateFrameInterval(e.target.value)}
                    aria-label="Frame extraction interval in seconds"
                    aria-describedby="youtube-frame-interval-help"
                    className="w-full bg-[#151c30] border border-slate-700/80 text-slate-100 text-xs rounded-xl pl-3.5 pr-14 py-2.5 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30 transition"
                  />
                  <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-[11px] text-slate-400">
                    seconds
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <input
                    type="range"
                    min="1"
                    max="120"
                    step="1"
                    value={rangeInterval}
                    onChange={(e) => updateFrameInterval(e.target.value)}
                    aria-label="Adjust frame extraction interval"
                    aria-valuetext={`Every ${rangeInterval} seconds`}
                    className="h-1.5 min-w-0 flex-1 cursor-pointer accent-indigo-500"
                  />
                  <span className="w-14 shrink-0 text-right font-mono text-[11px] text-slate-300">
                    {rangeInterval} sec
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-[10px] text-slate-500">Quick select</span>
                  {[5, 10, 30, 60].map((seconds) => {
                    const isSelected = rangeInterval === seconds;
                    return (
                      <button
                        key={seconds}
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() => updateFrameInterval(seconds)}
                        className={`rounded-md border px-2 py-1 text-[10px] transition ${
                          isSelected
                            ? 'border-indigo-500/50 bg-indigo-500/15 text-indigo-300'
                            : 'border-slate-700 bg-slate-800/60 text-slate-400 hover:border-slate-600 hover:text-slate-200'
                        }`}
                      >
                        {seconds}s
                      </button>
                    );
                  })}
                </div>
              </div>
              <p id="youtube-frame-interval-help" className="text-[11px] text-slate-500 mt-2">
                Capture one frame every 1-120 seconds. At 5 seconds, a 20-minute video yields about 240 frames.
              </p>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting || !isUrlValid}
            className="w-full h-11 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold rounded-xl shadow-sm transition disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2 cursor-pointer"
          >
            {submitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Connecting & Registering...
              </>
            ) : (
              <>
                <Play className="w-4 h-4 fill-current" />
                Extract Frames & Process Video
              </>
            )}
          </button>
        </form>

        {/* Error Alert */}
        {error && (
          <div className="flex items-center gap-2.5 p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-xs text-red-300">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-400" />
            <span>{error}</span>
          </div>
        )}

        {/* Success & Live Extraction Progress Alert */}
        {result?.success && (
          <div className="p-4 bg-emerald-500/10 border border-emerald-500/30 rounded-xl space-y-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-emerald-300">
              <CheckCircle className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>{result.message}</span>
            </div>

            {/* Extraction Status Badge & Counter */}
            <div className="flex flex-wrap items-center gap-3 pt-1 border-t border-emerald-500/20 text-xs">
              <div className="flex items-center gap-1.5 text-slate-300">
                <Clock className="w-3.5 h-3.5 text-indigo-400" />
                <span>Status:</span>
                <span className={`font-semibold px-2 py-0.5 rounded-full text-[11px] ${
                  statusValue === 'completed'
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                    : statusValue === 'failed'
                    ? 'bg-red-500/20 text-red-300 border border-red-500/30'
                    : 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 animate-pulse'
                }`}>
                  {statusLabel}
                </span>
              </div>

              <div className="flex items-center gap-1.5 text-slate-300">
                <ImageIcon className="w-3.5 h-3.5 text-cyan-400" />
                <span>Frames extracted:</span>
                <span className="font-semibold text-white">
                  {processingStatus?.frames_extracted ?? 0}
                </span>
              </div>
            </div>

            <p className="text-[11px] text-slate-400">
              Visual frames and transcript evidence will be available in the Dashboard and RAG chat.
            </p>
          </div>
        )}
      </div>

      {/* How It Works */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-white">How It Works</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { step: 'Step 1: Video Information', desc: 'Retrieve available video information.', icon: Info },
            { step: 'Step 2: Transcript', desc: 'Retrieve or generate the lecture transcript.', icon: FileText },
            { step: 'Step 3: Visual Frames', desc: 'Extract selected frames at the configured interval.', icon: ImageIcon },
            { step: 'Step 4: AI Learning', desc: 'Ask questions, generate notes and create quizzes.', icon: Sparkles }
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.step}
                className="bg-[#121827] border border-slate-800/80 rounded-2xl p-4 space-y-2"
              >
                <div className="w-8 h-8 rounded-lg bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-400">
                  <Icon className="w-4 h-4" />
                </div>
                <h4 className="text-xs font-semibold text-white">{item.step}</h4>
                <p className="text-[11px] text-slate-400 leading-relaxed">{item.desc}</p>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
