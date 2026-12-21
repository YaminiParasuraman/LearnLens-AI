import React, { useState, useEffect } from 'react';
import { FileText, ArrowRight, Sparkles, Loader2, Code2, Image as ImageIcon } from 'lucide-react';
import { fetchVideoNotes, generateNotes, subscribeToDataChanges } from '../../services/api';
import { stripNoteTimestampReferences } from '../../utils/studyNotes';
import AuthenticatedFrameImage from '../video/AuthenticatedFrameImage';

const SECTION_BADGES = {
  introduction: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  concepts: 'bg-purple-500/20 text-purple-400 border-purple-500/30',
  detailed_explanations: 'bg-violet-500/20 text-violet-400 border-violet-500/30',
  definitions: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
  formulas: 'bg-teal-500/20 text-teal-400 border-teal-500/30',
  examples: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
  diagrams: 'bg-rose-500/20 text-rose-400 border-rose-500/30',
  code: 'bg-cyan-500/20 text-cyan-400 border-cyan-500/30',
  key_points: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
  summary: 'bg-indigo-500/20 text-indigo-400 border-indigo-500/30',
  'A. Introduction': 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  'B. Important Concepts': 'bg-purple-500/20 text-purple-400 border-purple-500/30',
  'C. Important Definitions': 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
  'D. Important Examples': 'bg-amber-500/20 text-amber-400 border-amber-500/30',
  'E. Important Programs / Code': 'bg-cyan-500/20 text-cyan-400 border-cyan-500/30',
  'F. Important Diagrams': 'bg-rose-500/20 text-rose-400 border-rose-500/30',
  'G. Key Points': 'bg-orange-500/20 text-orange-400 border-orange-500/30',
  'H. Final Summary': 'bg-indigo-500/20 text-indigo-400 border-indigo-500/30'
};

export default function StudyNotesCard({ videoId, onViewAll }) {
  const [notesByVideoId, setNotesByVideoId] = useState({});
  const [loadingVideoId, setLoadingVideoId] = useState(null);
  const [generatingVideoId, setGeneratingVideoId] = useState(null);
  const [errorState, setErrorState] = useState(null);
  const notes = videoId ? notesByVideoId[videoId] || [] : [];
  const loading = loadingVideoId === videoId;
  const generating = generatingVideoId === videoId;
  const error = errorState?.videoId === videoId ? errorState.message : null;

  // Load notes whenever videoId changes
  useEffect(() => {
    if (!videoId) {
      setLoadingVideoId(null);
      return;
    }
    let cancelled = false;

    const load = async () => {
      if (cancelled) return;
      setLoadingVideoId(videoId);
      setErrorState(null);
      try {
        const data = await fetchVideoNotes(videoId);
        if (!cancelled) {
          setNotesByVideoId((current) => ({ ...current, [videoId]: data || [] }));
        }
      } catch (err) {
        if (!cancelled) setErrorState({ videoId, message: err.message });
      } finally {
        if (!cancelled) {
          setLoadingVideoId((current) => (current === videoId ? null : current));
        }
      }
    };
    load();
    const unsubscribe = subscribeToDataChanges('notes', load);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [videoId]);

  const handleGenerate = async () => {
    if (!videoId || generating) return;
    setGeneratingVideoId(videoId);
    setErrorState(null);
    try {
      const created = await generateNotes(videoId);
      setNotesByVideoId((current) => ({ ...current, [videoId]: created || [] }));
    } catch (err) {
      setErrorState({
        videoId,
        message: err.message || 'Failed to generate study notes',
      });
    } finally {
      setGeneratingVideoId((current) => (current === videoId ? null : current));
    }
  };

  return (
    <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800/80 rounded-2xl p-4 shadow-sm dark:shadow-lg flex flex-col justify-between h-full">
      {/* Header */}
      <div>
        <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0] dark:border-slate-800/80">
          <div className="flex items-center gap-2">
            <div className="text-[#2563EB] dark:text-blue-400">
              <FileText className="w-4 h-4" />
            </div>
            <h3 className="font-semibold text-[#172033] dark:text-white text-sm tracking-wide">Study Notes</h3>
            {notes.length > 0 && (
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-[#EFF6FF] dark:bg-blue-500/20 text-[#1D4ED8] dark:text-blue-400 font-mono">
                {notes.length} sections
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onViewAll}
              className="text-xs font-semibold text-[#2563EB] dark:text-indigo-400 hover:text-blue-700 dark:hover:text-indigo-300 inline-flex items-center gap-1 transition cursor-pointer"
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
                Clear, topic-focused explanations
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
              const badgeStyle = SECTION_BADGES[note.section_key] || SECTION_BADGES[note.title] || 'bg-slate-800 text-slate-300 border-slate-700';
              return (
                <div
                  key={note.id}
                  className="p-2.5 bg-[#F8FAFC] dark:bg-[#151c30] border border-[#E2E8F0] dark:border-slate-800/80 rounded-xl transition"
                >
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-1.5">
                      <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-md border ${badgeStyle}`}>
                        {stripNoteTimestampReferences(note.title)}
                      </span>
                      {note.code_snippet && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-[#ECFEFF] dark:bg-cyan-950 text-[#0E7490] dark:text-cyan-400 border border-[#A5F3FC] dark:border-cyan-800 font-mono inline-flex items-center gap-0.5">
                          <Code2 className="w-2.5 h-2.5" /> Code
                        </span>
                      )}
                      {(note.frame_id || note.frame_image_url) && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded bg-[#FEF2F2] dark:bg-rose-950 text-[#B91C1C] dark:text-rose-400 border border-[#FECACA] dark:border-rose-800 font-mono inline-flex items-center gap-0.5">
                          <ImageIcon className="w-2.5 h-2.5" /> Slide
                        </span>
                      )}
                    </div>

                  </div>

                  <p className="text-[11px] text-[#475569] dark:text-slate-300 line-clamp-2 leading-relaxed">
                    {stripNoteTimestampReferences(note.description).replace(/###/g, '').replace(/•/g, '• ')}
                  </p>
                  {note.frame_id && (
                    <AuthenticatedFrameImage
                      videoId={note.video_id ?? videoId}
                      frameId={note.frame_id}
                      alt={`Diagram for ${stripNoteTimestampReferences(note.title)}`}
                      containerClassName="relative mt-2 h-28 w-full overflow-hidden rounded-lg border border-slate-700"
                      imageClassName="h-full w-full object-contain"
                    />
                  )}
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

        </div>
      )}
    </div>
  );
}
