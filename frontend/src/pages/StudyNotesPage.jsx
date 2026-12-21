import React, { useState, useEffect, useRef } from 'react';
import {
  FileText,
  Sparkles,
  Loader2,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Copy,
  Check,
  Download,
  Image as ImageIcon,
  Code2,
  BookOpen,
  Search,
  X
} from 'lucide-react';
import {
  fetchVideos,
  fetchVideoNotes,
  generateNotes,
  downloadVideoNotes,
  subscribeToDataChanges
} from '../services/api';
import { stripNoteTimestampReferences } from '../utils/studyNotes';
import AuthenticatedFrameImage from '../components/video/AuthenticatedFrameImage';

const SECTION_CONFIG = {
  introduction: {
    icon: '💡',
    badge: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
    color: 'text-blue-400'
  },
  concepts: {
    icon: '🧠',
    badge: 'bg-purple-500/20 text-purple-400 border-purple-500/30',
    color: 'text-purple-400'
  },
  detailed_explanations: {
    icon: '🧩',
    badge: 'bg-violet-500/20 text-violet-400 border-violet-500/30',
    color: 'text-violet-400'
  },
  definitions: {
    icon: '📖',
    badge: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
    color: 'text-emerald-400'
  },
  formulas: {
    icon: '∑',
    badge: 'bg-teal-500/20 text-teal-400 border-teal-500/30',
    color: 'text-teal-400'
  },
  examples: {
    icon: '🧪',
    badge: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
    color: 'text-amber-400'
  },
  diagrams: {
    icon: '🖼️',
    badge: 'bg-rose-500/20 text-rose-400 border-rose-500/30',
    color: 'text-rose-400'
  },
  code: {
    icon: '💻',
    badge: 'bg-cyan-500/20 text-cyan-400 border-cyan-500/30',
    color: 'text-cyan-400'
  },
  key_points: {
    icon: '🎯',
    badge: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
    color: 'text-orange-400'
  },
  summary: {
    icon: '📝',
    badge: 'bg-indigo-500/20 text-indigo-400 border-indigo-500/30',
    color: 'text-indigo-400'
  },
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

/** Formats note text with headings, bold terms, and inline code. */
function FormattedContent({ text }) {
  if (!text) return null;

  const lines = stripNoteTimestampReferences(text).split('\n');

  const elements = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    const trimmed = line.trim();

    if (!trimmed) {
      index += 1;
      continue;
    }

    if (trimmed.startsWith('```')) {
      const codeLines = [];
      index += 1;
      while (index < lines.length && !lines[index].trim().startsWith('```')) {
        codeLines.push(lines[index]);
        index += 1;
      }
      if (index < lines.length) index += 1;
      elements.push(
        <pre
          key={`code-${index}`}
          className="note-code-block max-w-full overflow-x-auto whitespace-pre-wrap break-words rounded-lg border border-slate-300 bg-slate-100 px-3 py-3 font-mono text-[11px] leading-relaxed text-slate-800 dark:border-slate-700/80 dark:bg-slate-950/70 dark:text-slate-100"
        >
          <code>{codeLines.join('\n')}</code>
        </pre>
      );
      continue;
    }

    if (trimmed.includes('|') && index + 1 < lines.length && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$/.test(lines[index + 1].trim())) {
      const parseCells = (row) => row.trim().replace(/^\||\|$/g, '').split('|').map((cell) => cell.trim());
      const headers = parseCells(trimmed);
      const tableRows = [];
      index += 2;
      while (index < lines.length && lines[index].includes('|')) {
        const row = lines[index].trim();
        if (row) tableRows.push(parseCells(row));
        index += 1;
      }
      elements.push(
        <div key={`table-${index}`} className="w-full overflow-x-auto rounded-xl border border-slate-700/80">
          <table className="w-full table-fixed border-collapse text-xs">
            <thead className="bg-slate-800/90">
              <tr>
                {headers.map((header, columnIndex) => (
                  <th
                    key={columnIndex}
                    scope="col"
                    className="border-b border-r border-slate-700 px-3 py-2 text-left font-semibold text-indigo-200 last:border-r-0 align-top"
                  >
                    {renderFormattedSpans(header)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((row, rowIndex) => (
                <tr key={rowIndex} className="odd:bg-slate-900/20 even:bg-slate-900/40">
                  {headers.map((_, columnIndex) => (
                    <td
                      key={columnIndex}
                      className="break-words border-b border-r border-slate-800 px-3 py-2.5 text-slate-200 last:border-r-0 align-top"
                    >
                      {renderFormattedSpans(row[columnIndex] || '')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    if (/^#{1,4}\s+/.test(trimmed)) {
      const headingText = trimmed.replace(/^#+\s*/, '');
      const level = trimmed.match(/^#+/)?.[0].length || 3;
      const Heading = level <= 2 ? 'h3' : 'h4';
      elements.push(
        <Heading
          key={`heading-${index}`}
          className="mt-3 mb-1 flex items-center gap-1.5 text-xs font-bold tracking-wide text-indigo-300"
        >
          <span className="w-1.5 h-1.5 shrink-0 rounded-full bg-indigo-400" />
          <span>{renderFormattedSpans(headingText)}</span>
        </Heading>
      );
      index += 1;
      continue;
    }

    if (/^(?:•|-|\*)\s+/.test(trimmed)) {
      const items = [];
      while (index < lines.length) {
        const bullet = lines[index].trim();
        const match = bullet.match(/^(?:•|-|\*)\s+(.+)$/);
        if (!match) break;
        items.push(match[1]);
        index += 1;
      }
      elements.push(
        <ul key={`bullets-${index}`} className="space-y-1.5 pl-1">
          {items.map((item, itemIndex) => (
            <li key={itemIndex} className="flex items-start gap-2 text-xs leading-relaxed text-slate-200">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-400" />
              <span className="flex-1">{renderFormattedSpans(item)}</span>
            </li>
          ))}
        </ul>
      );
      continue;
    }

    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items = [];
      while (index < lines.length) {
        const numbered = lines[index].trim();
        const match = numbered.match(/^\d+[.)]\s+(.+)$/);
        if (!match) break;
        items.push(match[1]);
        index += 1;
      }
      elements.push(
        <ol key={`steps-${index}`} className="list-decimal space-y-1.5 pl-5 marker:font-semibold marker:text-indigo-300">
          {items.map((item, itemIndex) => (
            <li key={itemIndex} className="text-xs leading-relaxed text-slate-200 pl-1">
              {renderFormattedSpans(item)}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    elements.push(
      <p key={`paragraph-${index}`} className="text-xs leading-relaxed text-slate-300">
        {renderFormattedSpans(trimmed)}
      </p>
    );
    index += 1;
  }

  return <div className="space-y-2">{elements}</div>;
}

/** Parses **bold** and `code` inside a text line. */
function renderFormattedSpans(text) {
  const regex = /(\*\*.*?\*\*)|(`.*?`)/g;
  const parts = [];
  let lastIndex = 0;
  let match;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.substring(lastIndex, match.index));
    }

    const token = match[0];
    if (token.startsWith('**') && token.endsWith('**')) {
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
          className="note-inline-code mx-0.5 inline rounded-md border border-slate-300 bg-slate-100 px-1.5 py-0.5 align-baseline font-mono text-[11px] font-medium leading-[1.2] text-slate-700 break-words dark:border-slate-700/80 dark:bg-slate-800/90 dark:text-slate-200"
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

export default function StudyNotesPage({ onSelectTab }) {
  const [videos, setVideos] = useState([]);
  const [selectedVideoId, setSelectedVideoId] = useState(null);
  const [notes, setNotes] = useState([]);
  const [loadingVideos, setLoadingVideos] = useState(true);
  const [loadingNotes, setLoadingNotes] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [exportingFormat, setExportingFormat] = useState(null);
  const [exportFeedback, setExportFeedback] = useState(null);
  const [copiedCodeId, setCopiedCodeId] = useState(null);
  const [activeFilter, setActiveFilter] = useState('All');
  const [notesSearch, setNotesSearch] = useState('');
  const [collapsedSections, setCollapsedSections] = useState({});
  const [error, setError] = useState(null);
  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const exportMenuRef = useRef(null);

  useEffect(() => {
    const handleOutsideClick = (event) => {
      if (exportMenuRef.current && !exportMenuRef.current.contains(event.target)) {
        setExportMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, []);

  // Load videos list
  useEffect(() => {
    let cancelled = false;
    const loadVideos = async () => {
      try {
        const result = await fetchVideos();
        if (cancelled) return;
        const list = Array.isArray(result) ? result : [];
        setVideos(list);
        setSelectedVideoId((current) =>
          list.find((video) => Number(video.id) === Number(current))?.id ||
          list.find((video) => video.status === 'Completed')?.id ||
          list[0]?.id ||
          null
        );
      } catch (err) {
        if (!cancelled) setError('Failed to load videos: ' + err.message);
      } finally {
        if (!cancelled) setLoadingVideos(false);
      }
    };
    loadVideos();
    const unsubscribe = subscribeToDataChanges('videos', loadVideos);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  // Load notes for selected video
  useEffect(() => {
    if (!selectedVideoId) return;
    let cancelled = false;
    const load = async () => {
      setLoadingNotes(true);
      setError(null);
      try {
        const data = await fetchVideoNotes(selectedVideoId);
        if (!cancelled) setNotes(data || []);
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoadingNotes(false);
      }
    };
    load();
    const unsubscribe = subscribeToDataChanges('notes', load);
    return () => {
      cancelled = true;
      unsubscribe();
    };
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

  const handleExport = async (format) => {
    if (!selectedVideoId || exportingFormat) return;
    setExportMenuOpen(false);
    setExportingFormat(format);
    setExportFeedback(null);
    setError(null);
    try {
      const { blob, filename } = await downloadVideoNotes(selectedVideoId, format);
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = objectUrl;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      setExportFeedback(`Study notes downloaded as ${format === 'pdf' ? 'PDF' : 'Word'}.`);
    } catch (err) {
      setError(err.message || 'Failed to export study notes');
    } finally {
      setExportingFormat(null);
    }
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

  const filterTabs = [
    { id: 'All', label: 'All Topics' },
    ...Array.from(new Set(notes.map((note) => note.section_key).filter(Boolean))).map((key) => ({
      id: key,
      label: key.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
    }))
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
      (n.description && stripNoteTimestampReferences(n.description).toLowerCase().includes(q)) ||
      (n.code_snippet && n.code_snippet.toLowerCase().includes(q))
    );
  });

  return (
    <div className="p-3.5 sm:p-4 md:p-6 max-w-[1400px] mx-auto space-y-5 md:space-y-6 print-area">
      {/* Top Banner (Hidden when printing PDF) */}
      <div className="no-print flex flex-col md:flex-row md:items-center justify-between gap-4 bg-[#121827] border border-slate-800/80 rounded-2xl p-4 sm:p-5 shadow-lg">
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
              Clear, exam-ready notes organized around the ideas that matter.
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
            <div ref={exportMenuRef} className="relative">
              <button
                type="button"
                onClick={() => setExportMenuOpen((open) => !open)}
                disabled={Boolean(exportingFormat)}
                className="px-3 py-2 bg-indigo-900/40 hover:bg-indigo-900/60 text-indigo-300 border border-indigo-700/50 text-xs font-semibold rounded-xl transition inline-flex items-center gap-1.5 disabled:opacity-50"
                aria-haspopup="menu"
                aria-expanded={exportMenuOpen}
              >
                {exportingFormat ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Download className="w-3.5 h-3.5" />
                )}
                {exportingFormat ? 'Preparing Download...' : 'Download Notes'}
                <ChevronDown className={`w-3.5 h-3.5 transition-transform ${exportMenuOpen ? 'rotate-180' : ''}`} />
              </button>
              {exportMenuOpen && (
                <div
                  role="menu"
                  className="absolute right-0 mt-2 w-56 rounded-xl border border-slate-700 bg-[#151c30] p-1.5 shadow-2xl z-50"
                >
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => handleExport('pdf')}
                    className="w-full text-left px-3 py-2.5 rounded-lg text-xs font-medium text-slate-200 hover:bg-indigo-900/50 hover:text-white transition inline-flex items-center gap-2"
                  >
                    <FileText className="w-3.5 h-3.5 text-indigo-400" />
                    Download as PDF
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => handleExport('docx')}
                    className="w-full text-left px-3 py-2.5 rounded-lg text-xs font-medium text-slate-200 hover:bg-indigo-900/50 hover:text-white transition inline-flex items-center gap-2"
                  >
                    <FileText className="w-3.5 h-3.5 text-cyan-400" />
                    Download as Word (.docx)
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {error && (
        <div className="no-print p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-xs text-red-400">
          {error}
        </div>
      )}
      {exportFeedback && (
        <div role="status" className="no-print p-3 bg-emerald-500/10 border border-emerald-500/30 rounded-xl text-xs text-emerald-400">
          {exportFeedback}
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

          <div className="flex items-center gap-2 shrink-0 w-full sm:w-auto">
            <div className="relative flex-1 sm:flex-none">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={notesSearch}
                onChange={(e) => setNotesSearch(e.target.value)}
                placeholder="Search notes..."
                aria-label="Search within study notes"
                className="w-full sm:w-44 bg-[#121827] border border-slate-800 text-xs text-slate-200 placeholder-slate-500 rounded-xl pl-8 pr-7 py-2 min-h-[40px] focus:outline-none focus:border-indigo-500 transition"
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
          Generated from this lecture’s transcript and available visual evidence.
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
            Create concise revision notes from the concepts, explanations, examples, code, and diagrams actually covered.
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
          {!notes.some((note) => note.section_key === 'diagrams') &&
            (activeFilter === 'All' || activeFilter === 'diagrams') && (
              <div className="rounded-xl border border-slate-800/80 bg-[#121827] px-4 py-3">
                <div className="flex items-center gap-2">
                  <ImageIcon className="w-4 h-4 text-slate-500" />
                  <h3 className="text-sm font-semibold text-slate-200">Important Diagrams</h3>
                </div>
                <p className="mt-1.5 text-xs text-slate-400">
                  No important diagrams found in this lecture.
                </p>
              </div>
            )}
          {filteredNotes.map((note) => {
            const config = SECTION_CONFIG[note.section_key] || SECTION_CONFIG[note.title] || {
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
                  className="p-3.5 sm:p-4 flex flex-wrap items-center justify-between gap-2.5 cursor-pointer hover:bg-slate-800/30 transition select-none"
                >
                  <div className="flex items-center gap-2.5 min-w-0 flex-1">
                    <span className="text-xl shrink-0">{config.icon}</span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-bold text-white tracking-wide break-words">
                          {stripNoteTimestampReferences(note.title)}
                        </h3>
                        <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-md border ${config.badge}`}>
                          Exam Note
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-400 mt-0.5">
                        Grounded in lecture content
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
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
                    <FormattedContent text={note.description} />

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
                            <FormattedContent text={note.code_explanation} />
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
                              {stripNoteTimestampReferences(note.title)}
                            </h5>
                          </div>
                        </div>

                        {/* Render Actual Video Frame Image */}
                        <div className="relative rounded-xl overflow-hidden border border-slate-700 bg-black/40 group">
                          {note.frame_id ? (
                            <AuthenticatedFrameImage
                              videoId={note.video_id}
                              frameId={note.frame_id}
                              alt="Lecture Diagram Slide"
                              containerClassName="relative h-80 w-full"
                              imageClassName="mx-auto max-h-80 w-full object-contain"
                              loading="lazy"
                            />
                          ) : (
                            <img
                              src={note.frame_image_url}
                              alt="Lecture Diagram Slide"
                              className="mx-auto max-h-80 w-full object-contain"
                            />
                          )}
                        </div>

                        <p className="text-[11px] text-slate-400 italic text-center">
                          {stripNoteTimestampReferences(note.description).split('\n').filter(Boolean).slice(0, 2).join(' ')}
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
