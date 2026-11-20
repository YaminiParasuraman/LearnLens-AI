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
  FileText
} from 'lucide-react';
import { addYouTubeVideo, fetchVideoStatus } from '../services/api';

export default function YouTubePage({ onVideoAdded }) {
  const [url, setUrl] = useState('');
  const [title, setTitle] = useState('');
  const [interval, setInterval] = useState(10);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [processingStatus, setProcessingStatus] = useState(null);

  useEffect(() => {
    let timer;
    if (result?.video?.id && (processingStatus?.status === 'Uploaded' || processingStatus?.status === 'Processing')) {
      timer = setInterval(async () => {
        try {
          const statusData = await fetchVideoStatus(result.video.id);
          setProcessingStatus(statusData);
        } catch (e) {
          console.error("Status poll failed:", e);
        }
      }, 2500);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [result, processingStatus?.status]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!url.trim()) {
      setError('Please enter a video URL.');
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
        frame_interval: Number(interval) || 10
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
    <div className="p-6 max-w-2xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-red-600/20 border border-red-500/30 flex items-center justify-center text-red-400">
            <Youtube className="w-4 h-4" />
          </div>
          Add YouTube Lecture
        </h2>
        <p className="text-xs text-slate-400 mt-1">
          Paste a YouTube video link to extract transcripts and 10s visual frames for Multimodal RAG.
        </p>
      </div>

      {/* Form Card */}
      <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-6 shadow-xl space-y-5">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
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
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full bg-[#151c30] border border-slate-700/80 text-slate-100 text-xs rounded-xl px-3.5 py-2.5 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30 transition placeholder-slate-500"
              required
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Film className="w-3.5 h-3.5 text-purple-400" />
                Custom Lecture Title <span className="text-slate-500 font-normal">(Optional)</span>
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Intro to Machine Learning"
                className="w-full bg-[#151c30] border border-slate-700/80 text-slate-100 text-xs rounded-xl px-3.5 py-2.5 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30 transition placeholder-slate-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
                <Sliders className="w-3.5 h-3.5 text-cyan-400" />
                Frame Extraction Interval
              </label>
              <select
                value={interval}
                onChange={(e) => setInterval(Number(e.target.value))}
                className="w-full bg-[#151c30] border border-slate-700/80 text-slate-100 text-xs rounded-xl px-3.5 py-2.5 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30 transition"
              >
                <option value={5}>Every 5 seconds (High detail)</option>
                <option value={10}>Every 10 seconds (Default / Recommended)</option>
                <option value={20}>Every 20 seconds (Balanced)</option>
                <option value={30}>Every 30 seconds (Compact)</option>
              </select>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting || !url.trim()}
            className="w-full py-2.5 bg-gradient-to-r from-red-600 via-rose-600 to-purple-600 hover:from-red-500 hover:to-purple-500 text-white text-xs font-semibold rounded-xl shadow-lg shadow-red-600/25 transition disabled:opacity-50 flex items-center justify-center gap-2"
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
                  processingStatus?.status === 'Completed'
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                    : processingStatus?.status === 'Failed'
                    ? 'bg-red-500/20 text-red-300 border border-red-500/30'
                    : 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 animate-pulse'
                }`}>
                  {processingStatus?.status || result.video.status}
                </span>
              </div>

              <div className="flex items-center gap-1.5 text-slate-300">
                <ImageIcon className="w-3.5 h-3.5 text-cyan-400" />
                <span>Frames extracted:</span>
                <span className="font-semibold text-white">
                  {processingStatus?.frames_extracted ?? 0}
                </span>
              </div>

              <div className="flex items-center gap-1.5 text-slate-300">
                <FileText className="w-3.5 h-3.5 text-amber-400" />
                <span>OCR Text Frames:</span>
                <span className="font-semibold text-white">
                  {processingStatus?.ocr_frames_detected ?? 0}
                </span>
              </div>
            </div>

            <p className="text-[11px] text-slate-400">
              Visual frames and transcript evidence will be available in the Dashboard and RAG chat.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
