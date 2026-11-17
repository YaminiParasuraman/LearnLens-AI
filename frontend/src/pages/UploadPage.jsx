import React, { useState, useRef } from 'react';
import {
  Upload,
  FileVideo,
  CheckCircle,
  AlertCircle,
  Loader2,
  X,
  Film
} from 'lucide-react';
import { uploadVideo } from '../services/api';

const ALLOWED_TYPES = ['video/mp4', 'video/quicktime', 'video/webm'];
const MAX_SIZE_MB = 100;
const MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024;

export default function UploadPage({ onUploadComplete }) {
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState(null); // { success, message, video }
  const [error, setError] = useState(null);
  const inputRef = useRef(null);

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

    setUploading(true);
    setError(null);
    setResult(null);
    setProgress(0);

    try {
      const video = await uploadVideo(selectedFile, setProgress);
      setResult({
        success: true,
        message: `"${video.title}" uploaded successfully! Processing will begin shortly.`,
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
    <div className="p-6 max-w-2xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Upload className="w-5 h-5 text-purple-400" />
          Upload Video
        </h2>
        <p className="text-sm text-slate-400 mt-1">
          Upload lecture videos for AI-powered analysis, transcription, and study tools.
        </p>
      </div>

      {/* Drop Zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        className={`border-2 border-dashed rounded-2xl p-10 text-center cursor-pointer transition-all duration-200 ${dragOver
            ? 'border-purple-500 bg-purple-500/10'
            : 'border-slate-700 bg-[#121827] hover:border-slate-500 hover:bg-[#151d2f]'
          }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".mp4,.mov,.webm,.m4v"
          onChange={handleInputChange}
          className="hidden"
        />

        <div className="flex flex-col items-center gap-3">
          <div className={`w-14 h-14 rounded-2xl flex items-center justify-center ${dragOver ? 'bg-purple-500/20 text-purple-400' : 'bg-slate-800 text-slate-400'
            }`}>
            <FileVideo className="w-7 h-7" />
          </div>
          <div>
            <p className="text-sm font-medium text-white">
              {dragOver ? 'Drop your video here' : 'Drag & drop a video file, or click to browse'}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              MP4, MOV, WebM — Max {MAX_SIZE_MB} MB
            </p>
          </div>
        </div>
      </div>

      {/* Selected File Card */}
      {selectedFile && !uploading && !result && (
        <div className="bg-[#121827] border border-slate-800 rounded-xl p-4 flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-blue-500/20 flex items-center justify-center text-blue-400 shrink-0">
            <Film className="w-5 h-5" />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-white truncate">{selectedFile.name}</p>
            <p className="text-xs text-slate-400">{fileSizeMB} MB</p>
          </div>
          <button onClick={clearSelection} className="text-slate-500 hover:text-slate-300 transition">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Upload Progress */}
      {uploading && (
        <div className="bg-[#121827] border border-slate-800 rounded-xl p-4 space-y-3">
          <div className="flex items-center gap-3">
            <Loader2 className="w-5 h-5 text-blue-400 animate-spin" />
            <div className="flex-1">
              <p className="text-sm font-medium text-white">Uploading {selectedFile?.name}...</p>
              <p className="text-xs text-slate-400">{progress}%</p>
            </div>
          </div>
          <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-blue-500 to-purple-500 rounded-full transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      {/* Success Result */}
      {result?.success && (
        <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-4 flex items-start gap-3">
          <CheckCircle className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-emerald-300">{result.message}</p>
            <p className="text-xs text-emerald-400/70 mt-1">
              Status: {result.video.status} — The video will be processed in the background.
            </p>
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
          <p className="text-sm text-red-300">{error}</p>
        </div>
      )}

      {/* Upload Button */}
      {selectedFile && !uploading && !result && (
        <button
          onClick={handleUpload}
          className="w-full py-3 bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 text-white font-semibold rounded-xl hover:opacity-90 transition shadow-lg shadow-indigo-500/20"
        >
          Upload & Process Video
        </button>
      )}

      {/* Upload Another */}
      {result?.success && (
        <button
          onClick={clearSelection}
          className="w-full py-3 bg-[#1b233a] border border-slate-700 text-slate-300 font-medium rounded-xl hover:bg-[#1f2944] transition"
        >
          Upload Another Video
        </button>
      )}
    </div>
  );
}

