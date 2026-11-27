import React, { useState, useEffect } from 'react';
import { FileText, ArrowRight, Download, Sparkles, Loader2, Clock, Code2, Image as ImageIcon } from 'lucide-react';
import { fetchVideoNotes, generateNotes, downloadNotes } from '../../services/api';
import { parseTimestamp } from '../../utils/formatters';

const SECTION_BADGES = {
  'A. Introduction': 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  'B. Important Concepts': 'bg-purple-500/20 text-purple-400 border-purple-500/30',
  'C. Important Definitions': 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
  'D. Important Examples': 'bg-amber-500/20 text-amber-400 border-amber-500/30',
  'E. Important Programs / Code': 'bg-cyan-500/20 text-cyan-400 border-cyan-500/30',
  'F. Important Diagrams': 'bg-rose-500/20 text-rose-400 border-rose-500/30',
  'G. Key Points': 'bg-orange-500/20 text-orange-400 border-orange-500/30',
  'H. Final Summary': 'bg-indigo-500/20 text-indigo-400 border-indigo-500/30'
};

export default function StudyNotesCard({ videoId, onSeekTimestamp, onViewAll }) {
  const [notes, setNotes] = useState([]);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState(null);

  // Load notes whenever videoId changes
  useEffect(() => {
    if (!videoId) return;
    let cancelled = false;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const data = await fetchVideoNotes(videoId);
        if (!cancelled) setNotes(data || []);
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [videoId]);

  const handleGenerate = async () => {
    if (!videoId || generating) return;
    setGenerating(true);
    setError(null);
    try {
      const created = await generateNotes(videoId);
      setNotes(created || []);
    } catch (err) {
      setError(err.message || 'Failed to generate study notes');
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (e) => {
    e.stopPropagation();
    if (!videoId || downloading) return;
    setDownloading(true);
    try {
      await downloadNotes(videoId, `Study_Notes_Video_${videoId}.md`);
    } catch (err) {
      setError('Download failed: ' + err.message);
    } finally {
      setDownloading(false);
    }
  };

  const handleTimeClick = (e, tsStr) => {
    e.stopPropagation();
    if (onSeekTimestamp) {
      const sec = parseTimestamp(tsStr);
      onSeekTimestamp(sec);
    }
  };

  return (
    <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-4 shadow-lg flex flex-col justify-between h-full">
      {/* Header */}
      <div>
        <div className="flex items-center justify-between pb-3 border-b border-slate-800/80">
          <div className="flex items-center gap-2">
            <div className="text-blue-400">
              <FileText className="w-4 h-4" />
            </div>
            <h3 className="font-semibold text-white text-sm tracking-wide">Study Notes</h3>
            {notes.length > 0 && (
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-blue-500/20 text-blue-400 font-mono">
                {notes.length} sections
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onViewAll}
              className="text-xs font-semibold text-indigo-400 hover:text-indigo-300 inline-flex items-center gap-1 transition cursor-pointer"
            >
              <span>View Notes</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-2.5 p-2 bg-red-500/10 border border-red-500/30 rounded-xl text-[11px] text-red-400">
            {error}
          </div>
        )}

        {/* Content Body */}
        {loading ? (
          <div className="py-8 flex items-center justify-center text-slate-500 text-xs">
            <Loader2 className="w-4 h-4 animate-spin mr-2" />
            Loading study notes...
          </div>
        ) : notes.length === 0 ? (
          <div className="py-5 space-y-3">
            <p className="text-xs text-slate-400 leading-relaxed">
              Generate structured, exam-ready study notes grounded in this lecture:
            </p>
            <ul className="grid grid-cols-2 gap-1.5 text-[11px] text-slate-300">
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-purple-400 shrink-0" />
                Key concepts
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 shrink-0" />
                Definitions
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-orange-400 shrink-0" />
                Important points
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 shrink-0" />
                Diagrams &amp; code
              </li>
              <li className="flex items-center gap-1.5 col-span-2">
                <span className="w-1.5 h-1.5 rounded-full bg-blue-400 shrink-0" />
                Source timestamps
              </li>
            </ul>
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating || !videoId}
              className="w-full inline-flex items-center justify-center gap-2 px-3.5 py-2 bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 text-white text-xs font-semibold rounded-xl shadow-md shadow-indigo-600/30 transition disabled:opacity-50 cursor-pointer"
            >
              {generating ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Generating Notes...
                </>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5" />
                  Generate Notes
                </>
              )}
            </button>
          </div>
        ) : (
          <div className="mt-3 space-y-2">
            <div className="flex items-center justify-between text-[11px] px-1">
              <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                Notes available
              </span>
              {notes[0]?.created_at && (
                <span className="text-slate-500">
                  {new Date(notes[0].created_at).toLocaleDateString()}
                </span>
              )}
            </div>
            <div className="space-y-2 max-h-[220px] overflow-y-auto pr-1">
            {notes.map((note) => {
              const badgeStyle = SECTION_BADGES[note.title] || 'bg-slate-800 text-slate-300 border-slate-700';
              return (
                <div
                  key={note.id}
                  onClick={(e) => handleTimeClick(e, note.timestamp)}
                  className="p-2.5 bg-[#151c30] hover:bg-[#1a233d] border border-slate-800/80 rounded-xl cursor-pointer transition group"
                >
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-1.5">
                      <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-md border ${badgeStyle}`}>
                        {note.title}
                      </span>
                      {note.code_snippet && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-cyan-950 text-cyan-400 border border-cyan-800 font-mono inline-flex items-center gap-0.5">
                          <Code2 className="w-2.5 h-2.5" /> Code
                        </span>
                      )}
                      {(note.frame_id || note.frame_image_url) && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-rose-950 text-rose-400 border border-rose-800 font-mono inline-flex items-center gap-0.5">
                          <ImageIcon className="w-2.5 h-2.5" /> Slide
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={(e) => handleTimeClick(e, note.timestamp)}
                      title="Jump video to this timestamp"
                      className="font-mono text-[10px] font-medium px-2 py-0.5 rounded-md bg-blue-950/70 text-blue-400 hover:bg-blue-900 border border-blue-900/40 inline-flex items-center gap-1 transition"
                    >
                      <Clock className="w-2.5 h-2.5" />
                      {note.timestamp}
                    </button>
                  </div>

                  <p className="text-[11px] text-slate-300 line-clamp-2 leading-relaxed">
                    {note.description.replace(/###/g, '').replace(/•/g, '• ')}
                  </p>
                </div>
              );
            })}
            </div>
          </div>
        )}
      </div>

      {/* Footer Actions if notes exist */}
      {notes.length > 0 && (
        <div className="mt-3 pt-2.5 border-t border-slate-800/80 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating}
            className="text-[11px] text-slate-400 hover:text-slate-200 inline-flex items-center gap-1 transition disabled:opacity-50"
          >
            {generating ? (
              <Loader2 className="w-3 h-3 animate-spin" />
            ) : (
              <Sparkles className="w-3 h-3 text-purple-400" />
            )}
            <span>Regenerate</span>
          </button>

          <button
            type="button"
            onClick={handleDownload}
            disabled={downloading}
            className="text-[11px] text-indigo-400 hover:text-indigo-300 font-semibold inline-flex items-center gap-1 transition"
          >
            <Download className="w-3 h-3" />
            <span>Download .md</span>
          </button>
        </div>
      )}
    </div>
  );
}
