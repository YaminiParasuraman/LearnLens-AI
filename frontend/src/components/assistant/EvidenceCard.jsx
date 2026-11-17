import React from 'react';
import { CheckCircle2, Clock, ExternalLink, Image as ImageIcon, FileText } from 'lucide-react';

function parseTimestampToSeconds(ts) {
  if (typeof ts === 'number') return ts;
  if (!ts) return 0;
  const firstPart = ts.split(/–|-/)[0].trim();
  const parts = firstPart.split(':').map(Number);
  if (parts.length === 2) return (parts[0] || 0) * 60 + (parts[1] || 0);
  if (parts.length === 3) return (parts[0] || 0) * 3600 + (parts[1] || 0) * 60 + (parts[2] || 0);
  return 0;
}

export default function EvidenceCard({ evidence, onSeek }) {
  if (!evidence) return null;

  const seekSeconds = evidence.visualEvidence?.startTime !== undefined
    ? evidence.visualEvidence.startTime
    : (evidence.startTime !== undefined ? evidence.startTime : parseTimestampToSeconds(evidence.timeRange));

  const hasVisual = Boolean(evidence.visualEvidence?.imageUrl);

  return (
    <div className="bg-[#0e1628] border border-blue-500/30 rounded-xl p-3.5 shadow-sm space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
        <div className="flex items-center gap-2 text-emerald-400 font-semibold text-xs tracking-wide">
          <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          <span>Evidence from Lecture</span>
        </div>
        {hasVisual && (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium bg-indigo-950/80 text-indigo-300 border border-indigo-800/60">
            <ImageIcon className="w-3 h-3 text-indigo-400" />
            Multimodal (Audio + Visual)
          </span>
        )}
      </div>

      {/* Content Area: Thumbnail + Details */}
      <div className={`flex flex-col ${hasVisual ? 'sm:flex-row' : ''} gap-3 items-start`}>
        {/* Frame Thumbnail (Only when visual evidence is available - Requirement 8 & 11) */}
        {hasVisual && (
          <div
            className="w-full sm:w-48 aspect-video bg-black rounded-lg overflow-hidden border border-slate-700/80 shrink-0 relative group cursor-pointer shadow-md"
            onClick={() => onSeek && onSeek(seekSeconds)}
            title="Click to jump to this frame in the video"
          >
            <img
              src={evidence.visualEvidence.imageUrl}
              alt="Lecture Slide Frame"
              className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
            />
            <div className="absolute bottom-1 right-1 bg-black/80 px-1.5 py-0.5 rounded text-[10px] text-white font-mono flex items-center gap-1 border border-white/10">
              <Clock className="w-2.5 h-2.5 text-blue-400" />
              <span>{evidence.visualEvidence.timestamp || evidence.timeRange}</span>
            </div>
          </div>
        )}

        {/* Details Column */}
        <div className="flex-1 space-y-2.5 w-full">
          {/* Timestamp Pill */}
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-emerald-950/70 text-emerald-400 border border-emerald-800/50">
            <Clock className="w-3 h-3" />
            <span>Timestamp: {evidence.timeRange}</span>
          </div>

          {/* Transcript Evidence */}
          {evidence.summary && (
            <div className="space-y-1">
              <span className="text-[10px] uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1">
                <FileText className="w-3 h-3 text-indigo-400" />
                Transcript Evidence
              </span>
              <p className="text-xs text-slate-200 leading-relaxed italic bg-slate-900/60 p-2.5 rounded-lg border border-slate-800/80">
                "{evidence.summary}"
              </p>
            </div>
          )}

          {/* Visual Slide Explanation (Requirement 8) */}
          {hasVisual && evidence.visualEvidence?.description && (
            <div className="space-y-1">
              <span className="text-[10px] uppercase tracking-wider text-emerald-400 font-semibold flex items-center gap-1">
                <ImageIcon className="w-3 h-3 text-emerald-400" />
                Visual Slide Content
              </span>
              <p className="text-xs text-slate-300 leading-relaxed bg-slate-900/40 p-2.5 rounded-lg border border-slate-800/60">
                {evidence.visualEvidence.description}
              </p>
            </div>
          )}

          {/* View in Video Button (Requirement 8 & 9) */}
          <div className="pt-1">
            <button
              type="button"
              onClick={() => onSeek && onSeek(seekSeconds)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-blue-300 bg-blue-500/20 hover:bg-blue-500/30 border border-blue-500/30 transition shadow-sm"
            >
              <span>View in Video</span>
              <ExternalLink className="w-3 h-3" />
            </button>
          </div>
        </div>
      </div>

      {/* Footer Caption */}
      <div className="text-[11px] text-slate-400 border-t border-slate-800/80 pt-2 flex justify-between items-center">
        <span>Source: Segment {evidence.segmentId || '1'}</span>
        {hasVisual && evidence.visualEvidence?.relevanceScore ? (
          <span className="text-indigo-400 font-medium">
            Visual match: {Math.round(evidence.visualEvidence.relevanceScore * 100)}%
          </span>
        ) : (
          <span className="text-emerald-400 font-medium">Evidence Grounded</span>
        )}
      </div>
    </div>
  );
}
