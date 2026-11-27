import React, { useState, useEffect } from 'react';
import {
  Film,
  Play,
  Clock,
  FileText,
  AlertCircle,
  Search,
  Sparkles,
  Maximize2,
  X,
  ArrowUpDown,
  ChevronDown,
  ChevronUp
} from 'lucide-react';

export default function VisualFramesGallery({
  frames = [],
  status = 'Completed',
  errorMessage = null,
  currentPlaybackTime = 0,
  onSeekTimestamp,
  showOcrText = true
}) {
  const [filterQuery, setFilterQuery] = useState('');
  const [ocrOnly, setOcrOnly] = useState(false);
  const [sortAsc, setSortAsc] = useState(true);
  const [expandedOcr, setExpandedOcr] = useState({});
  const [selectedFrameModal, setSelectedFrameModal] = useState(null);
  const [loadedImages, setLoadedImages] = useState({});

  useEffect(() => {
    if (!selectedFrameModal) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setSelectedFrameModal(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedFrameModal]);

  const toggleOcrExpand = (e, frameId) => {
    e.stopPropagation();
    setExpandedOcr((prev) => ({ ...prev, [frameId]: !prev[frameId] }));
  };

  const handleImageLoaded = (frameId) => {
    setLoadedImages((prev) => ({ ...prev, [frameId]: true }));
  };

  const isProcessing = status === 'Processing' || status === 'Uploaded';
  const isFailed = status === 'Failed';

  // Filter and sort frames by timestamp
  const filteredFrames = frames
    .filter((f) => {
      if (ocrOnly && !(f.ocr_text && f.ocr_text.trim())) return false;
      if (!filterQuery.trim()) return true;
      const q = filterQuery.toLowerCase();
      const matchOcr = f.ocr_text && f.ocr_text.toLowerCase().includes(q);
      const matchTime = f.timestamp_formatted && f.timestamp_formatted.toLowerCase().includes(q);
      const matchDesc = f.visual_description && f.visual_description.toLowerCase().includes(q);
      return matchOcr || matchTime || matchDesc;
    })
    .sort((a, b) => (sortAsc ? a.timestamp - b.timestamp : b.timestamp - a.timestamp));

  const framesWithOcrCount = frames.filter((f) => f.ocr_text && f.ocr_text.trim()).length;

  return (
    <div className="flex flex-col h-full space-y-3">
      {/* Gallery Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-800/80">
        <div className="flex items-center gap-2">
          <div className="w-5 h-5 rounded-md bg-purple-500/20 text-purple-400 flex items-center justify-center">
            <Film className="w-3 h-3" />
          </div>
          <span className="text-xs font-semibold text-white tracking-wide">
            Extracted Lecture Frames
          </span>
          <span className="text-[11px] text-purple-300 font-mono bg-purple-950/60 border border-purple-800/50 px-2 py-0.5 rounded-full">
            {frames.length}
          </span>
          {showOcrText && framesWithOcrCount > 0 && (
            <span className="hidden sm:inline-flex items-center gap-1 text-[10px] text-amber-300 font-medium bg-amber-950/50 border border-amber-800/50 px-2 py-0.5 rounded-full">
              <FileText className="w-2.5 h-2.5 text-amber-400" />
              {framesWithOcrCount} with OCR text
            </span>
          )}
        </div>

        {/* Search & Controls */}
        {frames.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            {showOcrText && framesWithOcrCount > 0 && (
              <button
                type="button"
                onClick={() => setOcrOnly((v) => !v)}
                className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium border transition cursor-pointer ${
                  ocrOnly
                    ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                    : 'bg-slate-900/90 text-slate-400 border-slate-800 hover:text-slate-200'
                }`}
              >
                <FileText className="w-3 h-3" />
                <span>With OCR</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setSortAsc((v) => !v)}
              title={sortAsc ? 'Sorted oldest first' : 'Sorted newest first'}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium bg-slate-900/90 text-slate-400 border border-slate-800 hover:text-slate-200 transition cursor-pointer"
            >
              <ArrowUpDown className="w-3 h-3" />
              <span>{sortAsc ? '00:00 ↑' : '00:00 ↓'}</span>
            </button>
            <div className="relative w-full sm:w-44">
              <Search className="w-3 h-3 text-slate-500 absolute left-2.5 top-2" />
              <input
                type="text"
                value={filterQuery}
                onChange={(e) => setFilterQuery(e.target.value)}
                placeholder="Search slides or OCR..."
                className="w-full bg-slate-900/90 border border-slate-800 text-[11px] text-slate-200 placeholder-slate-500 rounded-lg pl-7 pr-6 py-1 focus:outline-none focus:border-purple-500 transition-colors"
              />
              {filterQuery && (
                <button
                  type="button"
                  onClick={() => setFilterQuery('')}
                  aria-label="Clear frame search"
                  className="absolute right-2 top-1.5 text-slate-500 hover:text-slate-300 text-xs cursor-pointer"
                >
                  ×
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Main Body */}
      {isProcessing ? (
        <div className="flex flex-col items-center justify-center py-12 px-4 gap-3 text-center bg-slate-900/30 rounded-xl border border-slate-800/60">
          <div className="relative">
            <div className="w-10 h-10 rounded-full border-2 border-purple-500/20 border-t-purple-500 animate-spin" />
            <Film className="w-4 h-4 text-purple-400 absolute inset-0 m-auto" />
          </div>
          <div className="space-y-1">
            <p className="text-xs font-semibold text-slate-200">
              Extracting Video Frames & Running OCR...
            </p>
            <p className="text-[11px] text-slate-400 max-w-xs">
              FFmpeg is capturing lecture slides at regular intervals and Tesseract OCR is reading on-screen diagrams &amp; code.
            </p>
          </div>
          <div className="flex items-center gap-2 text-[10px] text-purple-300 bg-purple-950/40 border border-purple-800/40 px-3 py-1 rounded-full animate-pulse">
            <Sparkles className="w-3 h-3" />
            <span>Processing frames in background</span>
          </div>
        </div>
      ) : isFailed ? (
        <div className="flex flex-col items-center justify-center py-10 px-4 gap-2 text-center bg-red-950/20 rounded-xl border border-red-900/40">
          <AlertCircle className="w-7 h-7 text-red-400 mb-1" />
          <p className="text-xs font-semibold text-red-300">
            Frame extraction failed
          </p>
          <p className="text-[11px] text-slate-400 max-w-sm">
            {errorMessage || 'An error occurred while processing video frames.'}
          </p>
        </div>
      ) : frames.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-12 px-4 gap-2 text-center bg-slate-900/20 rounded-xl border border-slate-800/50">
          <Film className="w-8 h-8 text-slate-600 mb-1" />
          <p className="text-xs font-semibold text-slate-300">
            No visual frames available
          </p>
          <p className="text-[11px] text-slate-500 max-w-xs">
            No frames have been extracted for this video yet. Frames will appear once extraction is complete.
          </p>
        </div>
      ) : filteredFrames.length === 0 ? (
        <div className="py-8 text-center text-xs text-slate-500">
          No frames match "{filterQuery}".
        </div>
      ) : (
        /* Responsive Mobile-Friendly Frame Grid (1 col on small phones, 2 on tablet/desktop) */
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {filteredFrames.map((frame) => {
            const isCurrent =
              currentPlaybackTime >= frame.timestamp &&
              currentPlaybackTime < frame.timestamp + 15;
            const hasOcr = Boolean(frame.ocr_text && frame.ocr_text.trim());
            const imgUrl =
              frame.image_url || `/api/videos/${frame.video_id}/frames/${frame.id}/image`;

            return (
              <div
                key={frame.id}
                onClick={() => onSeekTimestamp && onSeekTimestamp(frame.timestamp)}
                className={`group relative flex flex-col rounded-xl overflow-hidden cursor-pointer transition-all duration-200 border bg-[#0b0f19] ${
                  isCurrent
                    ? 'border-purple-500 ring-2 ring-purple-500/40 shadow-lg shadow-purple-950/50'
                    : 'border-slate-800/90 hover:border-purple-500/60 hover:bg-[#101626] shadow-sm'
                }`}
                title={`Click to seek video to ${frame.timestamp_formatted}`}
              >
                {/* Thumbnail Container */}
                <div className="relative aspect-video w-full bg-slate-950 overflow-hidden">
                  {/* Skeleton placeholder while loading image */}
                  {!loadedImages[frame.id] && (
                    <div className="absolute inset-0 flex items-center justify-center bg-slate-900/80 animate-pulse">
                      <Film className="w-5 h-5 text-slate-700" />
                    </div>
                  )}

                  <img
                    src={imgUrl}
                    alt={`Frame at ${frame.timestamp_formatted}`}
                    loading="lazy"
                    onLoad={() => handleImageLoaded(frame.id)}
                    className={`w-full h-full object-cover transition-transform duration-300 group-hover:scale-105 ${
                      loadedImages[frame.id] ? 'opacity-100' : 'opacity-0'
                    }`}
                    onError={(e) => {
                      e.target.onerror = null;
                      e.target.style.display = 'none';
                    }}
                  />

                  {/* Dark gradient overlay on hover */}
                  <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-black/20 group-hover:from-black/60 transition-colors" />

                  {/* Play & Timestamp Badge (Top Right) */}
                  <div className="absolute top-2 right-2 flex items-center gap-1.5">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-mono font-semibold bg-black/75 backdrop-blur-sm text-white border border-white/10 shadow-sm">
                      <Play className="w-2.5 h-2.5 text-purple-400 fill-purple-400" />
                      {frame.timestamp_formatted}
                    </span>
                  </div>

                  {/* Frame Index Badge (Top Left) */}
                  <div className="absolute top-2 left-2">
                    <span className="text-[9px] font-mono font-medium text-slate-300 bg-black/60 backdrop-blur-sm px-1.5 py-0.5 rounded border border-white/5">
                      #{frame.frame_index}
                    </span>
                  </div>

                  {/* Hover Overlay: Zoom & Seek CTA */}
                  <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/40 backdrop-blur-[1px] gap-2">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedFrameModal(frame);
                      }}
                      className="p-1.5 rounded-lg bg-slate-900/90 hover:bg-slate-800 text-slate-200 border border-slate-700 shadow-md transition"
                      title="Enlarge slide preview"
                    >
                      <Maximize2 className="w-3.5 h-3.5" />
                    </button>
                    <div className="px-2.5 py-1 rounded-lg bg-purple-600 hover:bg-purple-500 text-white font-medium text-[11px] flex items-center gap-1 shadow-md shadow-purple-600/30">
                      <Play className="w-3 h-3 fill-current" />
                      <span>Seek</span>
                    </div>
                  </div>
                </div>

                {/* Frame Details & OCR Section */}
                <div className="p-2.5 flex-1 flex flex-col justify-between space-y-2">
                  <div className="flex items-center justify-between text-[11px]">
                    <div className="flex items-center gap-1.5 text-purple-300 font-mono font-medium">
                      <Clock className="w-3 h-3 text-purple-400" />
                      <span>{frame.timestamp_formatted}</span>
                    </div>
                    {showOcrText && (hasOcr ? (
                      <span className="inline-flex items-center gap-1 text-[9px] font-semibold uppercase tracking-wider text-amber-400 bg-amber-950/60 border border-amber-800/40 px-1.5 py-0.5 rounded">
                        <FileText className="w-2.5 h-2.5" />
                        OCR Text
                      </span>
                    ) : (
                      <span className="text-[10px] text-slate-500">No text</span>
                    ))}
                  </div>

                  {/* OCR Text Display (Expandable) */}
                  {showOcrText && hasOcr && (
                    <div className="bg-[#141b2d] border border-amber-900/30 rounded-lg p-2 space-y-1">
                      <div className="flex items-center justify-between text-[9px] text-amber-400/90 font-semibold uppercase tracking-wider">
                        <span>Detected Slide Text</span>
                        {frame.ocr_text.length > 90 && (
                          <button
                            type="button"
                            onClick={(e) => toggleOcrExpand(e, frame.id)}
                            className="inline-flex items-center gap-0.5 text-amber-300 hover:text-white normal-case font-medium cursor-pointer"
                          >
                            {expandedOcr[frame.id] ? (
                              <>
                                <span>Less</span>
                                <ChevronUp className="w-2.5 h-2.5" />
                              </>
                            ) : (
                              <>
                                <span>Expand</span>
                                <ChevronDown className="w-2.5 h-2.5" />
                              </>
                            )}
                          </button>
                        )}
                      </div>
                      <p
                        className={`text-[10px] font-mono text-slate-300 leading-snug select-text whitespace-pre-wrap break-words ${
                          expandedOcr[frame.id] ? '' : 'line-clamp-2'
                        }`}
                      >
                        {frame.ocr_text}
                      </p>
                    </div>
                  )}

                  {/* Visual Description if available and no OCR */}
                  {!hasOcr && frame.visual_description && (
                    <p className="text-[10px] text-slate-400 leading-relaxed line-clamp-2 italic">
                      {frame.visual_description}
                    </p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Modal / Lightbox for Full-Resolution Frame Preview */}
      {selectedFrameModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Slide Preview Frame ${selectedFrameModal.frame_index}`}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm"
          onClick={() => setSelectedFrameModal(null)}
        >
          <div
            className="relative max-w-3xl w-full bg-[#121827] border border-purple-500/40 rounded-2xl overflow-hidden shadow-2xl space-y-3 p-4"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-white">
                  Slide Preview · Frame #{selectedFrameModal.frame_index}
                </span>
                <span className="text-xs font-mono text-purple-400 bg-purple-950/80 px-2 py-0.5 rounded border border-purple-800/50">
                  {selectedFrameModal.timestamp_formatted}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setSelectedFrameModal(null)}
                className="w-7 h-7 rounded-lg bg-slate-800 text-slate-400 hover:text-white flex items-center justify-center transition"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Modal Image */}
            <div className="relative aspect-video w-full rounded-xl overflow-hidden bg-black border border-slate-800 shadow-md">
              <img
                src={
                  selectedFrameModal.image_url ||
                  `/api/videos/${selectedFrameModal.video_id}/frames/${selectedFrameModal.id}/image`
                }
                alt={`Frame ${selectedFrameModal.frame_index}`}
                className="w-full h-full object-contain"
              />
            </div>

            {/* Modal OCR / Description Text */}
            {selectedFrameModal.ocr_text && (
              <div className="bg-[#0b0f19] border border-amber-900/40 rounded-xl p-3 space-y-1">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-amber-400 flex items-center gap-1">
                  <FileText className="w-3 h-3 text-amber-400" />
                  OCR Extracted Slide Text
                </span>
                <pre className="text-xs font-mono text-amber-100/90 whitespace-pre-wrap leading-relaxed max-h-32 overflow-y-auto">
                  {selectedFrameModal.ocr_text}
                </pre>
              </div>
            )}

            {/* Modal Action Footer */}
            <div className="flex items-center justify-between pt-2 border-t border-slate-800 text-xs">
              <span className="text-slate-400 text-[11px]">
                Click Seek to jump the video directly to this frame.
              </span>
              <button
                type="button"
                onClick={() => {
                  if (onSeekTimestamp) {
                    onSeekTimestamp(selectedFrameModal.timestamp);
                  }
                  setSelectedFrameModal(null);
                }}
                className="px-4 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 text-white font-medium flex items-center gap-1.5 transition shadow-md shadow-purple-600/30"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                <span>Seek to {selectedFrameModal.timestamp_formatted}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
