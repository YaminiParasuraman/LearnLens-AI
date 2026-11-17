import React, { useState } from 'react';
import { UploadCloud, Film, ArrowRight } from 'lucide-react';
import { formatTimestamp } from '../utils/formatters';

export default function HomePage({ onSelectVideo }) {
  const [videos, setVideos] = useState([
    { id: 1, title: 'Sample Lecture: Neural Networks Intro.mp4', duration: 1240, status: 'ready' },
    { id: 2, title: 'Python Asyncio Deep Dive.mp4', duration: 840, status: 'ready' }
  ]);
  const [uploading, setUploading] = useState(false);

  const handleFileUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    // Simulating file upload
    setTimeout(() => {
      const newVid = {
        id: Date.now(),
        title: file.name,
        duration: 360,
        status: 'ready'
      };
      setVideos((prev) => [newVid, ...prev]);
      setUploading(false);
    }, 1000);
  };

  return (
    <div className="max-w-5xl mx-auto py-10 px-4">
      {/* Hero Header */}
      <div className="text-center mb-10">
        <h1 className="text-3xl font-bold text-slate-900 mb-2">Video RAG Learning Assistant</h1>
        <p className="text-slate-600 max-w-xl mx-auto text-sm">
          Upload educational videos, extract insights, and ask questions with direct timestamp citations.
          Built to run smoothly on an 8 GB RAM laptop.
        </p>
      </div>

      {/* Upload Box */}
      <div className="mb-10 p-8 border-2 border-dashed border-indigo-200 rounded-2xl bg-indigo-50/50 hover:bg-indigo-50 transition text-center">
        <UploadCloud className="w-12 h-12 text-indigo-500 mx-auto mb-3" />
        <h3 className="text-base font-semibold text-slate-800 mb-1">Upload a Video File</h3>
        <p className="text-xs text-slate-500 mb-4">MP4, MKV, WebM up to 500MB</p>
        <label className="inline-flex items-center px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg cursor-pointer text-sm font-medium shadow-sm transition">
          <span>{uploading ? 'Processing Video...' : 'Select Video'}</span>
          <input
            type="file"
            accept="video/*"
            className="hidden"
            disabled={uploading}
            onChange={handleFileUpload}
          />
        </label>
      </div>

      {/* Video Library */}
      <div>
        <h2 className="text-lg font-semibold text-slate-900 mb-4">Your Video Library</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {videos.map((vid) => (
            <div
              key={vid.id}
              onClick={() => onSelectVideo(vid)}
              className="p-4 bg-white rounded-xl border border-slate-200 hover:border-indigo-400 hover:shadow-md cursor-pointer transition flex items-center justify-between group"
            >
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg bg-indigo-100 text-indigo-600 flex items-center justify-center">
                  <Film className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-slate-800 group-hover:text-indigo-600 transition truncate max-w-xs">
                    {vid.title}
                  </h4>
                  <p className="text-xs text-slate-500">
                    Duration: {formatTimestamp(vid.duration)} • <span className="text-emerald-600 font-medium capitalize">{vid.status}</span>
                  </p>
                </div>
              </div>
              <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-indigo-600 group-hover:translate-x-1 transition" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

