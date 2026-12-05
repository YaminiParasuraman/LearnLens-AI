import React from 'react';
import { CheckCircle2, Clock, ExternalLink, Image as ImageIcon, FileText } from 'lucide-react';

function parseTimestampToSeconds(ts) {
  if (typeof ts === 'number') {
    return Number.isFinite(ts) && ts >= 0 ? ts : null;
  }
  if (typeof ts !== 'string' || !ts.trim()) return null;

  const match = ts.match(/(?:^|[^\d])(\d{1,2}):([0-5]\d)(?::([0-5]\d))?(?!\d)/);
  if (!match) return null;
  if (match[3] !== undefined) {
    return Number(match[1]) * 3600 + Number(match[2]) * 60 + Number(match[3]);
  }
  return Number(match[1]) * 60 + Number(match[2]);
}

function getSeekSeconds(value, timestamp) {
  if (typeof value === 'number' && Number.isFinite(value) && value >= 0) {
    return value;
  }
  if (typeof value === 'string' && value.trim()) {
    const numericValue = Number(value);
    if (Number.isFinite(numericValue) && numericValue >= 0) return numericValue;
  }
  return parseTimestampToSeconds(timestamp);
}

export default function EvidenceCard({ evidence, sources = [], onSeek }) {
  if (!evidence) return null;

  const seekSeconds = getSeekSeconds(
    evidence.startTime ?? evidence.visualEvidence?.startTime,
    evidence.timeRange
  );
  const visualSeekSeconds = getSeekSeconds(
    evidence.visualEvidence?.startTime,
    evidence.visualEvidence?.timestamp
  );

  const hasVisual = Boolean(evidence.visualEvidence?.imageUrl);
  const hasTimestamp = Boolean(evidence.timeRange && evidence.timeRange.trim()) && seekSeconds !== null;
  const primarySource = Array.isArray(sources) ? sources[0] : null;
  const primarySourceMatches = Boolean(
    primarySource &&
    evidence.startTime !== undefined &&
    Number(primarySource.start_time) === Number(evidence.startTime) &&
    (!evidence.summary || primarySource.text?.includes(evidence.summary))
  );
  const extraSources = Array.isArray(sources)
    ? (primarySourceMatches ? sources.slice(1) : sources)
    : [];

  return (
    <div className="bg-white dark:bg-[#0e1628] border border-[#CBD5E1] dark:border-slate-700/80 rounded-xl p-3.5 shadow-sm space-y-3 min-w-0">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#E2E8F0] dark:border-slate-800/80 pb-2">
        <div className="flex items-center gap-2 text-[#047857] dark:text-emerald-400 font-semibold text-xs tracking-wide">
          <CheckCircle2 className="w-4 h-4 text-[#059669] dark:text-emerald-400" />
          <span>Evidence from Lecture</span>
        </div>
        {hasVisual && (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium bg-[#EEF2FF] dark:bg-indigo-950/80 text-[#3730A3] dark:text-indigo-300 border border-[#C7D2FE] dark:border-indigo-800/60">
            <ImageIcon className="w-3 h-3 text-[#2563EB] dark:text-indigo-400" />
            Multimodal (Audio + Visual)
          </span>
        )}
      </div>

      {/* Content Area: Thumbnail + Details */}
      <div className={`flex flex-col ${hasVisual ? 'sm:flex-row' : ''} gap-3 items-start`}>
        {/* Frame Thumbnail */}
        {hasVisual && (
          <div
            className={`w-full sm:w-48 aspect-video bg-black rounded-lg overflow-hidden border border-[#CBD5E1] dark:border-slate-700/80 shrink-0 relative group shadow-sm dark:shadow-md ${
              visualSeekSeconds !== null ? 'cursor-pointer' : ''
            }`}
            onClick={() => visualSeekSeconds !== null && onSeek && onSeek(visualSeekSeconds, evidence.videoId)}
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
        <div className="flex-1 space-y-2.5 w-full min-w-0">
          {/* Clickable Timestamp Pill */}
          {hasTimestamp ? (
            <button
              type="button"
              onClick={() => onSeek && onSeek(seekSeconds, evidence.videoId)}
              title={`Jump to ${evidence.timeRange} in video`}
              className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#ECFDF5] hover:bg-[#D1FAE5] dark:bg-emerald-950/70 dark:hover:bg-emerald-900/70 text-[#047857] dark:text-emerald-400 border border-[#A7F3D0] dark:border-emerald-800/50 transition cursor-pointer"
            >
              <Clock className="w-3 h-3 shrink-0 text-[#047857] dark:text-emerald-400" />
              <span>{evidence.timeRange}</span>
            </button>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#F1F5F9] dark:bg-slate-800 text-[#64748B] dark:text-slate-400 border border-[#E2E8F0] dark:border-slate-700">
              <Clock className="w-3 h-3 shrink-0" />
              <span>Timestamp unavailable</span>
            </span>
          )}

          {evidence.summary && (
            <p className="text-xs text-[#475569] dark:text-slate-300 leading-relaxed break-words line-clamp-3">
              {evidence.summary}
            </p>
          )}

          {/* View in Video Button */}
          {hasTimestamp && (
            <div className="pt-1">
              <button
                type="button"
                onClick={() => onSeek && onSeek(seekSeconds, evidence.videoId)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-[#1D4ED8] dark:text-blue-300 bg-[#EFF6FF] dark:bg-blue-500/20 hover:bg-[#DBEAFE] dark:hover:bg-blue-500/30 border border-[#BFDBFE] dark:border-blue-500/30 transition shadow-sm cursor-pointer"
              >
                <span>View in Video</span>
                <ExternalLink className="w-3 h-3" />
              </button>
            </div>
          )}

          {/* Additional Evidence Segments */}
          {extraSources.length > 0 && (
            <div className="pt-2 border-t border-[#E2E8F0] dark:border-slate-800/80 space-y-2">
              {extraSources.map((src, idx) => (
                <div key={src.chunk_id || idx} className="space-y-1">
                  {src.timestamp && getSeekSeconds(src.start_time, src.timestamp) !== null ? (
                    <button
                      type="button"
                      onClick={() =>
                        onSeek &&
                        onSeek(
                          getSeekSeconds(src.start_time, src.timestamp),
                          src.video_id ?? evidence.videoId
                        )
                      }
                      title={`Jump to ${src.timestamp} in video`}
                      className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-medium bg-[#ECFDF5] hover:bg-[#D1FAE5] dark:bg-emerald-950/70 dark:hover:bg-emerald-900/70 text-[#047857] dark:text-emerald-400 border border-[#A7F3D0] dark:border-emerald-800/50 transition cursor-pointer"
                    >
                      <Clock className="w-2.5 h-2.5 shrink-0" />
                      <span>{src.timestamp}</span>
                    </button>
                  ) : null}
                  {src.text && (
                    <p className="text-[11px] text-[#64748B] dark:text-slate-400 line-clamp-2 leading-relaxed">
                      {src.text}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Footer Caption */}
      <div className="text-[11px] text-[#64748B] dark:text-slate-400 border-t border-[#E2E8F0] dark:border-slate-800/80 pt-2 flex justify-between items-center font-medium">
        <span>Source: Segment {evidence.segmentId || '1'}</span>
        {hasVisual && evidence.visualEvidence?.relevanceScore ? (
          <span className="text-[#2563EB] dark:text-indigo-400 font-semibold">
            Visual match: {Math.round(evidence.visualEvidence.relevanceScore * 100)}%
          </span>
        ) : (
          <span className="text-[#047857] dark:text-emerald-400 font-semibold">Evidence Grounded</span>
        )}
      </div>
    </div>
  );
}
