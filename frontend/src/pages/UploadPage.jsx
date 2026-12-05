import React, { useState, useRef } from 'react';
import {
  Upload,
  FileVideo,
  CheckCircle,
  AlertCircle,
  Loader2,
  X,
  Film,
  Sparkles,
  FileText,
  Brain,
  Info
} from 'lucide-react';
import { uploadVideo } from '../services/api';
import { usePreferences } from '../contexts/PreferencesContext';

const ALLOWED_TYPES = ['video/mp4', 'video/quicktime', 'video/webm'];
const MAX_SIZE_MB = 100;
const MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024;

export default function UploadPage({ onUploadComplete }) {
  const { preferences } = usePreferences();
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [frameInterval, setFrameInterval] = useState(null);
  const [result, setResult] = useState(null); // { success, message, video }
  const [error, setError] = useState(null);
  const inputRef = useRef(null);
  const frameIntervalValue = frameInterval ?? String(preferences.frameInterval || '10');

  const validateFile = (file) => {
    if (!file) return 'No file selected.';
    const ext = file.name.split('.').pop().toLowerCase();
    const validExts = ['mp4', 'mov', 'webm', 'm4v'];
    if (!validExts.includes(ext)) {
      return `Invalid file type (.${ext}). Allowed: MP4, MOV, WebM, M4V.`;
    }
    if (file.size > MAX_SIZE_BYTES) {
      return `File too large (${(file.size / 1024 / 1024).toFixed(1)} MB). Maximum: ${MAX_SIZE_MB} MB.`;
    }
    return null;
  };

  const handleFileSelect = (file) => {
    setResult(null);
    setError(null);
    setProgress(0);

    const validationError = validateFile(file);
    if (validationError) {
      setError(validationError);
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files[0];
    handleFileSelect(file);
  };

  const handleInputChange = (e) => {
    const file = e.target.files[0];
    if (file) handleFileSelect(file);
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    const intervalSeconds = Number(frameIntervalValue);
    if (!Number.isInteger(intervalSeconds) || intervalSeconds < 1 || intervalSeconds > 120) {
      setError('Frame extraction interval must be a whole number between 1 and 120 seconds.');
      return;
    }

    setUploading(true);
    setError(null);
    setResult(null);
    setProgress(0);

    try {
      const video = await uploadVideo(selectedFile, setProgress, intervalSeconds);
      setResult({
        success: true,
        message: `"${video.title}" uploaded. Your video is becoming ready while its transcript and frames are processed.`,
        video
      });
      setSelectedFile(null);
      if (onUploadComplete) onUploadComplete(video);
    } catch (err) {
      setError(err.message || 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const clearSelection = () => {
    setSelectedFile(null);
    setError(null);
    setResult(null);
    setProgress(0);
    if (inputRef.current) inputRef.current.value = '';
  };

  const fileSizeMB = selectedFile ? (selectedFile.size / 1024 / 1024).toFixed(1) : 0;

  return (
    <div className="p-4 md:p-6 max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start gap-3">
        <div className="w-10 h-10 rounded-xl bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-400 shrink-0 mt-0.5">
          <Upload className="w-5 h-5" />
        </div>
        <div>
          <h2 className="text-xl font-bold text-white tracking-tight">Upload Video</h2>
          <p className="text-sm text-slate-400 mt-1">
            Upload your lecture videos to generate transcripts, extract important frames, and create AI-powered study materials.
          </p>
        </div>
      </div>

      {/* Drop Zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        className={`border-2 border-dashed rounded-2xl p-8 md:p-12 text-center cursor-pointer transition-all duration-200 ${
          dragOver
            ? 'border-indigo-500 bg-indigo-500/10'
            : 'border-slate-700/80 bg-[#121827] hover:border-indigo-500/50 hover:bg-[#151d2f]'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".mp4,.mov,.webm,.m4v"
          onChange={handleInputChange}
          className="hidden"
        />

        <div className="flex flex-col items-center gap-4">
          <div
            className={`w-16 h-16 rounded-2xl flex items-center justify-center transition-colors ${
              dragOver
                ? 'bg-indigo-500/20 text-indigo-400 border border-indigo-500/30'
                : 'bg-slate-800/80 text-slate-400 border border-slate-700/60'
            }`}
          >
            <FileVideo className="w-8 h-8" />
          </div>
          <div className="space-y-1">
            <p className="text-base font-semibold text-white">
              {dragOver ? 'Drop your lecture video here' : 'Drag and drop your lecture video here'}
            </p>
            <p className="text-xs text-slate-400">
              or browse files from your device
            </p>
          </div>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              inputRef.current?.click();
            }}
            className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition shadow-sm cursor-pointer"
          >
            Browse Files
          </button>
          <p className="text-[11px] text-slate-500">
            Supported formats: MP4, MOV, WebM, M4V &bull; Max {MAX_SIZE_MB} MB
          </p>
        </div>
      </div>

      {/* Selected File Preview Card */}
      {selectedFile && !uploading && !result && (
        <div className="bg-[#121827] border border-slate-800 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-400 shrink-0">
              <Film className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-semibold text-white truncate">{selectedFile.name}</p>
              <p className="text-xs text-slate-400">
                {fileSizeMB} MB &bull; {selectedFile.type || selectedFile.name.split('.').pop().toUpperCase()} &bull; Ready to upload
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <label htmlFor="upload-frame-interval" className="text-xs text-slate-300">
              Frame every
            </label>
            <input
              id="upload-frame-interval"
              type="number"
              min="1"
              max="120"
              step="1"
              value={frameIntervalValue}
              onChange={(event) => setFrameInterval(event.target.value)}
              aria-label="Frame extraction interval in seconds"
              className="w-16 px-2 py-2 rounded-xl bg-[#151c30] border border-slate-700 text-xs text-white outline-none focus:border-indigo-500"
            />
            <span className="text-xs text-slate-400">sec</span>
            <button
              type="button"
              onClick={clearSelection}
              className="px-3 py-2 rounded-xl text-xs font-medium text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 border border-slate-700 transition cursor-pointer"
            >
              Remove
            </button>
            <button
              type="button"
              onClick={handleUpload}
              className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition shadow-sm cursor-pointer"
            >
              Extract &amp; Process
            </button>
          </div>
        </div>
      )}

      {/* Upload Progress */}
      {uploading && (
        <div className="bg-[#121827] border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center gap-3">
            <Loader2 className="w-5 h-5 text-indigo-400 animate-spin shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-white truncate">Uploading {selectedFile?.name}…</p>
              <p className="text-xs text-slate-400">{progress}% uploaded</p>
            </div>
          </div>
          <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-indigo-500 rounded-full transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      {/* Success Result */}
      {result?.success && (
        <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <CheckCircle className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-emerald-300">{result.message}</p>
              <p className="text-xs text-emerald-400/80 mt-1">
                Status: {result.video.status} — Background processing has been scheduled.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={clearSelection}
            className="px-3.5 py-2 bg-[#151c30] border border-slate-700 text-slate-200 text-xs font-medium rounded-xl hover:bg-[#1b243d] transition shrink-0 cursor-pointer"
          >
            Upload Another
          </button>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-2xl p-4 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
          <p className="text-sm text-red-300">{error}</p>
        </div>
      )}

      {/* Supported File Information */}
      <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-4 flex items-start gap-3">
        <Info className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
        <div className="text-xs text-slate-400 space-y-1">
          <p className="font-semibold text-slate-200">Supported File &amp; Processing Information</p>
          <p>
            Accepted formats: <span className="text-slate-300">MP4, MOV, WebM, M4V</span> &bull; Maximum file size: <span className="text-slate-300">{MAX_SIZE_MB} MB</span>.
          </p>
          <p>
            Uploaded lectures are processed in the background to extract speech-to-text transcripts, key video frames, and RAG embeddings.
          </p>
        </div>
      </div>

      {/* How It Works */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-white">How It Works</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { step: 'Step 1: Upload Lecture', desc: 'Upload your lecture video.', icon: Upload },
            { step: 'Step 2: Extract Content', desc: 'Extract audio, transcripts and relevant video frames.', icon: Film },
            { step: 'Step 3: AI Analysis', desc: 'Analyze the transcript and extracted visual content.', icon: Brain },
            { step: 'Step 4: Start Learning', desc: 'Ask questions, generate notes and create quizzes.', icon: Sparkles }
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

