import React, { useState, useEffect } from 'react';
import {
  FileText,
  Download,
  Sparkles,
  Loader2,
  Clock,
  Play,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Copy,
  Check,
  Printer,
  Image as ImageIcon,
  Code2,
  BookOpen,
  Search,
  X
} from 'lucide-react';
import { fetchVideos, fetchVideoNotes, generateNotes, downloadNotes } from '../services/api';
import { parseTimestamp } from '../utils/formatters';

const SECTION_CONFIG = {
  'A. Introduction': {
    icon: '💡',
    badge: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
    color: 'text-blue-400'
  },
  'B. Important Concepts': {
    icon: '🧠',
    badge: 'bg-purple-500/20 text-purple-400 border-purple-500/30',
    color: 'text-purple-400'
  },
  'C. Important Definitions': {
    icon: '📖',
    badge: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
    color: 'text-emerald-400'
  },
  'D. Important Examples': {
    icon: '🧪',
    badge: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
    color: 'text-amber-400'
  },
  'E. Important Programs / Code': {
    icon: '💻',
    badge: 'bg-cyan-500/20 text-cyan-400 border-cyan-500/30',
    color: 'text-cyan-400'
  },
  'F. Important Diagrams': {
    icon: '🖼️',
    badge: 'bg-rose-500/20 text-rose-400 border-rose-500/30',
    color: 'text-rose-400'
  },
  'G. Key Points': {
    icon: '🎯',
    badge: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
    color: 'text-orange-400'
  },
  'H. Final Summary': {
    icon: '📝',
    badge: 'bg-indigo-500/20 text-indigo-400 border-indigo-500/30',
    color: 'text-indigo-400'
  }
};

/** Formats text with markdown headings, bold terms, code, and clickable timestamps */
function FormattedContent({ text, onSeekTimestamp }) {
  if (!text) return null;

  const lines = text.split('\n');

  return (
    <div className="space-y-2">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} className="h-1" />;

        // Subheading (### or ####)
        if (trimmed.startsWith('###')) {
          const headingText = trimmed.replace(/^#+\s*/, '');
          return (
            <h4
              key={idx}
              className="text-xs font-bold text-indigo-300 mt-3 mb-1 tracking-wide flex items-center gap-1.5"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 shrink-0" />
              <span>{renderFormattedSpans(headingText, onSeekTimestamp)}</span>
            </h4>
          );
        }

        // Bullet points
        if (trimmed.startsWith('•') || trimmed.startsWith('-')) {
          const bulletText = trimmed.replace(/^[•\-]\s*/, '');
          return (
            <div key={idx} className="flex items-start gap-2 text-xs text-slate-200 leading-relaxed pl-1">
              <span className="text-indigo-400 mt-1 shrink-0">•</span>
              <div className="flex-1">{renderFormattedSpans(bulletText, onSeekTimestamp)}</div>
            </div>
          );
        }

        // Regular paragraph line
        return (
          <p key={idx} className="text-xs text-slate-300 leading-relaxed">
            {renderFormattedSpans(trimmed, onSeekTimestamp)}
          </p>
        );
      })}
    </div>
  );
}

/** Parses [MM:SS] timestamps, **bold**, and `code` inside a text line */
function renderFormattedSpans(text, onSeekTimestamp) {
  // Regex to match [MM:SS], **bold**, and `code`
  const regex = /(\[\d{1,2}:\d{2}\])|(\*\*.*?\*\*)|(`.*?`)/g;
  const parts = [];
  let lastIndex = 0;
  let match;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.substring(lastIndex, match.index));
    }

    const token = match[0];
    if (token.startsWith('[') && token.endsWith(']')) {
      // Clickable Timestamp
      const ts = token.slice(1, -1);
      parts.push(
        <button
          key={match.index}
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            if (onSeekTimestamp) onSeekTimestamp(parseTimestamp(ts));
          }}
          title={`Seek video to ${ts}`}
          className="inline-flex items-center gap-1 font-mono text-[10px] font-semibold px-1.5 py-0.5 rounded bg-blue-950/80 text-blue-400 hover:bg-blue-900 border border-blue-800/50 mx-1 transition cursor-pointer"
        >
          <Clock className="w-2.5 h-2.5" />
          <span>{ts}</span>
        </button>
      );
    } else if (token.startsWith('**') && token.endsWith('**')) {
      // Bold text
      parts.push(
        <strong key={match.index} className="font-semibold text-white">
          {token.slice(2, -2)}
        </strong>
      );
    } else if (token.startsWith('`') && token.endsWith('`')) {
      // Inline code
      parts.push(
        <code
          key={match.index}
          className="px-1.5 py-0.5 rounded bg-slate-800/90 font-mono text-[11px] text-pink-300 border border-slate-700/60"
        >
          {token.slice(1, -1)}
        </code>
      );
    }

    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    parts.push(text.substring(lastIndex));
  }

  return parts;
}

export default function StudyNotesPage({ onSeekTimestamp, onSelectTab }) {
  const [videos, setVideos] = useState([]);
  const [selectedVideoId, setSelectedVideoId] = useState(null);
  const [notes, setNotes] = useState([]);
  const [loadingVideos, setLoadingVideos] = useState(true);
  const [loadingNotes, setLoadingNotes] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [copiedCodeId, setCopiedCodeId] = useState(null);
  const [activeFilter, setActiveFilter] = useState('All');
  const [notesSearch, setNotesSearch] = useState('');
  const [collapsedSections, setCollapsedSections] = useState({});
  const [error, setError] = useState(null);

  // Load videos list
  useEffect(() => {
    async function init() {
      try {
        const list = await fetchVideos();
        setVideos(list || []);
        if (list && list.length > 0) {
          const completed = list.find((v) => v.status === 'Completed');
          setSelectedVideoId(completed ? completed.id : list[0].id);
        }
      } catch (err) {
        setError('Failed to load videos: ' + err.message);
      } finally {
        setLoadingVideos(false);
      }
    }
    init();
  }, []);

  // Load notes for selected video
  useEffect(() => {
    if (!selectedVideoId) return;
    async function load() {
      setLoadingNotes(true);
      setError(null);
      try {
        const data = await fetchVideoNotes(selectedVideoId);
        setNotes(data || []);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoadingNotes(false);
      }
    }
    load();
  }, [selectedVideoId]);

  const handleGenerate = async () => {
    if (!selectedVideoId || generating) return;
    setGenerating(true);
    setError(null);
    try {
      const created = await generateNotes(selectedVideoId);
      setNotes(created || []);
      setCollapsedSections({});
    } catch (err) {
      setError(err.message || 'Failed to generate study notes');
    } finally {
      setGenerating(false);
    }
  };

  const handleDownloadMarkdown = async () => {
    if (!selectedVideoId || downloading) return;
    setDownloading(true);
    try {
      const vid = videos.find((v) => v.id === selectedVideoId);
      const titleSlug = (vid?.title || 'Lecture').replace(/[^a-zA-Z0-9]/g, '_');
      await downloadNotes(selectedVideoId, `Study_Notes_${titleSlug}.md`);
    } catch (err) {
      setError('Download failed: ' + err.message);
    } finally {
      setDownloading(false);
    }
  };

  const handlePrintPDF = () => {
    window.print();
  };

  const toggleSection = (id) => {
    setCollapsedSections((prev) => ({
      ...prev,
      [id]: !prev[id]
    }));
  };

  const toggleAllSections = () => {
    const allCollapsed = notes.every((n) => collapsedSections[n.id]);
    const newState = {};
    if (!allCollapsed) {
      notes.forEach((n) => {
        newState[n.id] = true;
      });
    }
    setCollapsedSections(newState);
  };

  const handleCopyCode = (noteId, codeText) => {
    if (!codeText) return;
    navigator.clipboard.writeText(codeText);
    setCopiedCodeId(noteId);
    setTimeout(() => setCopiedCodeId(null), 2000);
  };

  const selectedVideo = videos.find((v) => v.id === selectedVideoId);

  // Filters: All + 8 Sections
  const filterTabs = [
    { id: 'All', label: 'All Sections' },
    { id: 'introduction', label: 'A. Intro' },
    { id: 'concepts', label: 'B. Concepts' },
    { id: 'definitions', label: 'C. Definitions' },
    { id: 'examples', label: 'D. Examples' },
    { id: 'code', label: 'E. Code' },
    { id: 'diagrams', label: 'F. Diagrams' },
    { id: 'key_points', label: 'G. Key Points' },
    { id: 'summary', label: 'H. Summary' }
  ];

  const filteredNotes = notes.filter((n) => {
    const matchesTab =
      activeFilter === 'All' ||
      n.section_key === activeFilter ||
      n.title.toLowerCase().includes(activeFilter.replace('_', ' '));
    if (!matchesTab) return false;
    if (!notesSearch.trim()) return true;
    const q = notesSearch.toLowerCase();
    return (
      (n.title && n.title.toLowerCase().includes(q)) ||
      (n.description && n.description.toLowerCase().includes(q)) ||
      (n.code_snippet && n.code_snippet.toLowerCase().includes(q))
    );
  });

  return (
    <div className="p-4 md:p-6 max-w-[1400px] mx-auto space-y-6 print-area">
      {/* Top Banner (Hidden when printing PDF) */}
      <div className="no-print flex flex-col md:flex-row md:items-center justify-between gap-4 bg-[#121827] border border-slate-800/80 rounded-2xl p-5 shadow-lg">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => onSelectTab && onSelectTab('dashboard')}
            className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-700 text-slate-300 transition"
            title="Back to Dashboard"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-pulse" />
              <h2 className="text-lg font-bold text-white tracking-wide">
                Structured Educational Study Notes
              </h2>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Exam-ready notes with code blocks, line-by-line breakdowns, lecture diagrams & source timestamps.
            </p>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2.5">
          {videos.length > 0 && (
            <select
              value={selectedVideoId || ''}
              onChange={(e) => setSelectedVideoId(Number(e.target.value))}
              className="bg-[#151c30] border border-slate-700 text-slate-200 text-xs rounded-xl px-3 py-2 outline-none focus:border-indigo-500 max-w-full"
            >
              {videos.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.title} ({v.status})
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating || !selectedVideoId}
            className="px-3.5 py-2 bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 text-white text-xs font-semibold rounded-xl shadow-md shadow-indigo-600/30 transition disabled:opacity-50 inline-flex items-center gap-1.5"
          >
            {generating ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                Synthesizing Structured Notes...
              </>
            ) : (
              <>
                <Sparkles className="w-3.5 h-3.5" />
                {notes.length > 0 ? 'Regenerate Notes' : 'Generate Notes'}
              </>
            )}
          </button>

          {notes.length > 0 && (
            <>
              <button
                type="button"
                onClick={handleDownloadMarkdown}
                disabled={downloading}
                className="px-3 py-2 bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold rounded-xl border border-slate-700 transition inline-flex items-center gap-1.5"
                title="Download as Markdown file"
              >
                {downloading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                Download (.md)
              </button>

              <button
                type="button"
                onClick={handlePrintPDF}
                className="px-3 py-2 bg-indigo-900/40 hover:bg-indigo-900/60 text-indigo-300 border border-indigo-700/50 text-xs font-semibold rounded-xl transition inline-flex items-center gap-1.5"
                title="Print or Save as PDF"
              >
                <Printer className="w-3.5 h-3.5" />
                Download PDF
              </button>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="no-print p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-xs text-red-400">
          {error}
        </div>
      )}

      {/* Filter Tabs, Search & Expand/Collapse All */}
      {notes.length > 0 && (
        <div className="no-print flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
            {filterTabs.map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveFilter(tab.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap transition-all cursor-pointer ${
                  activeFilter === tab.id
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'bg-[#121827] text-slate-400 hover:text-slate-200 border border-slate-800/80 hover:bg-slate-800/60'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-2" />
              <input
                type="text"
                value={notesSearch}
                onChange={(e) => setNotesSearch(e.target.value)}
                placeholder="Search notes..."
                aria-label="Search within study notes"
                className="bg-[#121827] border border-slate-800 text-xs text-slate-200 placeholder-slate-500 rounded-xl pl-8 pr-7 py-1.5 w-40 sm:w-44 focus:outline-none focus:border-indigo-500 transition"
              />
              {notesSearch && (
                <button
                  type="button"
                  onClick={() => setNotesSearch('')}
                  aria-label="Clear notes search"
                  className="absolute right-2 top-1.5 text-slate-500 hover:text-slate-300 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={toggleAllSections}
              className="text-xs text-slate-400 hover:text-slate-200 whitespace-nowrap px-2.5 py-1.5 rounded-xl border border-slate-800 hover:bg-slate-800/80 transition shrink-0 cursor-pointer"
            >
              {notes.every((n) => collapsedSections[n.id]) ? 'Expand All' : 'Collapse All'}
            </button>
          </div>
        </div>
      )}

      {/* Printable Document Header (Only shown during print / PDF) */}
      <div className="hidden print:block mb-6 border-b border-slate-300 pb-4">
        <h1 className="text-2xl font-bold text-slate-900">
          Study Notes: {selectedVideo?.title || 'Lecture Notes'}
        </h1>
        <p className="text-xs text-slate-600 mt-1">
          Source Duration: {selectedVideo?.duration ? `${Math.floor(selectedVideo.duration / 60)} mins` : 'N/A'} • 
          Generated from verified lecture transcript & frame evidence.
        </p>
      </div>

      {/* Notes Display Area */}
      {loadingNotes ? (
        <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-16 flex flex-col items-center justify-center text-slate-400">
          <Loader2 className="w-8 h-8 animate-spin text-blue-500 mb-3" />
          <p className="text-sm">Loading structured study notes...</p>
        </div>
      ) : notes.length === 0 ? (
        <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-16 text-center">
          <BookOpen className="w-12 h-12 text-slate-600 mx-auto mb-4" />
          <h3 className="text-base font-semibold text-white mb-1">
            No Study Notes Available for {selectedVideo?.title || 'this video'}
          </h3>
          <p className="text-xs text-slate-400 max-w-lg mx-auto mb-6">
            Generate 8 structured sections (Introduction, Concepts, Definitions, Examples, Code Blocks,
            Diagrams, Key Points, Summary) without conversational subtitles or subtitle repetitions.
          </p>
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating || !selectedVideoId}
            className="px-5 py-2.5 bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 text-white text-xs font-semibold rounded-xl shadow-lg shadow-indigo-600/30 transition disabled:opacity-50 inline-flex items-center gap-2"
          >
            {generating ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Synthesizing Exam Notes...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Generate Structured Notes Now
              </>
            )}
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {filteredNotes.map((note) => {
            const config = SECTION_CONFIG[note.title] || {
              icon: '📌',
              badge: 'bg-slate-800 text-slate-300 border-slate-700',
              color: 'text-slate-300'
            };
            const isCollapsed = collapsedSections[note.id];

            return (
              <div
                key={note.id}
                className="print-card bg-[#121827] border border-slate-800/80 rounded-2xl shadow-lg transition overflow-hidden"
              >
                {/* Section Header Card */}
                <div
                  onClick={() => toggleSection(note.id)}
                  className="p-4 flex items-center justify-between cursor-pointer hover:bg-slate-800/30 transition select-none"
                >
                  <div className="flex items-center gap-3">
                    <span className="text-xl">{config.icon}</span>
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-bold text-white tracking-wide">
                          {note.title}
                        </h3>
                        <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-md border ${config.badge}`}>
                          Exam Note
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-400 mt-0.5">
                        Grounded in lecture content • Primary timestamp: {note.timestamp}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {/* Timestamp Seek Button */}
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        if (onSeekTimestamp) {
                          onSeekTimestamp(parseTimestamp(note.timestamp));
                        }
                        if (onSelectTab) onSelectTab('dashboard');
                      }}
                      title="Seek video on Dashboard"
                      className="no-print font-mono text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-blue-950/70 text-blue-400 hover:bg-blue-900 border border-blue-900/40 inline-flex items-center gap-1.5 transition"
                    >
                      <Clock className="w-3 h-3" />
                      <span>[{note.timestamp}]</span>
                      <Play className="w-2.5 h-2.5 fill-current ml-0.5" />
                    </button>

                    {/* Collapse / Expand Toggle */}
                    <div className="no-print text-slate-400 hover:text-white p-1">
                      {isCollapsed ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
                    </div>
                  </div>
                </div>

                {/* Section Body */}
                {!isCollapsed && (
                  <div className="p-5 pt-1 border-t border-slate-800/60 space-y-4">
                    {/* Main Structured Text Content */}
                    <FormattedContent text={note.description} onSeekTimestamp={onSeekTimestamp} />

                    {/* Special Display: Programming Code Block (Section E) */}
                    {note.code_snippet && (
                      <div className="print-code mt-4 rounded-xl border border-slate-800 bg-[#090d16] overflow-hidden shadow-md">
                        {/* IDE Code Bar */}
                        <div className="flex items-center justify-between px-3 py-2 bg-[#0e1320] border-b border-slate-800/80">
                          <div className="flex items-center gap-2">
                            <div className="flex items-center gap-1.5">
                              <span className="w-2.5 h-2.5 rounded-full bg-red-500/80" />
                              <span className="w-2.5 h-2.5 rounded-full bg-amber-500/80" />
                              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500/80" />
                            </div>
                            <span className="text-[11px] font-mono text-cyan-400 font-medium ml-2">
                              Lecture Code Example
                            </span>
                          </div>

                          <button
                            type="button"
                            onClick={() => handleCopyCode(note.id, note.code_snippet)}
                            className="no-print text-[11px] text-slate-400 hover:text-white inline-flex items-center gap-1 px-2 py-0.5 rounded hover:bg-slate-800 transition cursor-pointer"
                          >
                            {copiedCodeId === note.id ? (
                              <>
                                <Check className="w-3 h-3 text-emerald-400" />
                                <span className="text-emerald-400">Copied!</span>
                              </>
                            ) : (
                              <>
                                <Copy className="w-3 h-3" />
                                <span>Copy Code</span>
                              </>
                            )}
                          </button>
                        </div>

                        {/* Code Listing with Line Numbers */}
                        <div className="p-3 font-mono text-xs overflow-x-auto flex">
                          <div className="select-none text-slate-600 pr-3 border-r border-slate-800/80 text-right space-y-1">
                            {note.code_snippet.split('\n').map((_, lIdx) => (
                              <div key={lIdx}>{lIdx + 1}</div>
                            ))}
                          </div>
                          <pre className="pl-3 text-slate-100 flex-1 leading-relaxed">
                            {note.code_snippet}
                          </pre>
                        </div>

                        {/* Line-by-Line Explanation */}
                        {note.code_explanation && (
                          <div className="p-3.5 bg-[#0d121f] border-t border-slate-800/80 text-xs text-slate-300">
                            <h5 className="font-semibold text-white mb-2 flex items-center gap-1.5">
                              <Code2 className="w-3.5 h-3.5 text-cyan-400" />
                              Line-by-Line Explanation:
                            </h5>
                            <FormattedContent text={note.code_explanation} onSeekTimestamp={onSeekTimestamp} />
                          </div>
                        )}
                      </div>
                    )}

                    {/* Special Display: Diagram & Frame Reference (Section F) */}
                    {(note.frame_image_url || note.frame_id) && (
                      <div className="mt-4 p-4 rounded-xl border border-slate-800 bg-[#0d121f] space-y-3">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <ImageIcon className="w-4 h-4 text-rose-400" />
                            <h5 className="text-xs font-bold text-white">
                              Actual Lecture Slide / Diagram Frame
                            </h5>
                          </div>
                          <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">
                            Captured at [{note.timestamp}]
                          </span>
                        </div>

                        {/* Render Actual Video Frame Image */}
                        <div className="relative rounded-xl overflow-hidden border border-slate-700 bg-black/40 group">
                          <img
                            src={note.frame_image_url || `/api/videos/${note.video_id}/frames/${note.frame_id}/image`}
                            alt="Lecture Diagram Slide"
                            className="w-full max-h-80 object-contain mx-auto"
                            onError={(e) => {
                              e.target.style.display = 'none';
                            }}
                          />
                        </div>

                        <p className="text-[11px] text-slate-400 italic text-center">
                          Figure: Official educational slide from video lecture demonstrating core architecture.
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
