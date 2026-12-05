import React from 'react';
import { AlertCircle, BookOpen, Sparkles } from 'lucide-react';
import { usePreferences } from '../../contexts/PreferencesContext';
import EvidenceCard from './EvidenceCard';
import { getMessageEvidence } from './useAssistantChat';

function parseTimestampToSeconds(timestamp) {
  const match = timestamp.match(/\d{1,2}:[0-5]\d(?::[0-5]\d)?/);
  if (!match) return null;

  const parts = match[0].split(':').map(Number);
  const seconds =
    parts.length === 3
      ? parts[0] * 3600 + parts[1] * 60 + parts[2]
      : parts[0] * 60 + parts[1];
  return Number.isFinite(seconds) ? seconds : null;
}

function renderTextWithTimestampLinks(text, onSeek, videoId, keyPrefix) {
  const timestampPattern =
    /(^|[^\d:\[])(\[?\d{1,2}:[0-5]\d(?::[0-5]\d)?(?:\s*[-–—]\s*\d{1,2}:[0-5]\d(?::[0-5]\d)?)?\]?)(?![\d:])/g;
  const parts = [];
  let lastIndex = 0;
  let match;

  while ((match = timestampPattern.exec(text)) !== null) {
    const tokenStart = match.index + match[1].length;
    const timestamp = match[2];
    const seconds = parseTimestampToSeconds(timestamp);
    parts.push(text.slice(lastIndex, tokenStart));

    if (seconds !== null && onSeek && videoId != null) {
      parts.push(
        <button
          key={`${keyPrefix}-${tokenStart}`}
          type="button"
          onClick={() => onSeek(seconds, videoId)}
          aria-label={`Jump to ${timestamp.replace(/[\[\]]/g, '')} in video`}
          className="inline rounded px-1 py-0.5 font-medium text-blue-700 dark:text-blue-300 underline decoration-dotted underline-offset-2 hover:text-blue-900 dark:hover:text-blue-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 touch-manipulation"
        >
          {timestamp}
        </button>
      );
    } else {
      parts.push(timestamp);
    }

    lastIndex = tokenStart + timestamp.length;
  }

  parts.push(text.slice(lastIndex));
  return parts;
}

function formatMessageContent(text, onSeek, videoId) {
  if (!text) return null;
  const parts = text.split(/(```[\s\S]*?```)/g);
  return parts.map((part, index) => {
    if (part.startsWith('```') && part.endsWith('```')) {
      const code = part.replace(/^```[^\n]*\n?/, '').replace(/```$/, '');
      return (
        <pre
          key={index}
          className="my-2 p-3 rounded-xl bg-slate-100 dark:bg-[#090d16] border border-slate-200 dark:border-slate-800 text-xs text-slate-800 dark:text-slate-200 overflow-x-auto font-mono"
        >
          <code>{code}</code>
        </pre>
      );
    }
    return (
      <p key={index} className="whitespace-pre-wrap break-words leading-relaxed">
        {renderTextWithTimestampLinks(part, onSeek, videoId, index)}
      </p>
    );
  });
}

export default function AssistantMessage({ message, videoId, onSeek }) {
  const { preferences } = usePreferences();
  const evidence = preferences.showTimestamps
    ? getMessageEvidence(message, videoId)
    : null;

  return (
    <div className="space-y-3">
      <div className="flex items-start gap-2.5">
        <div className={`w-6 h-6 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
          message.isError
            ? 'bg-[#FEF2F2] dark:bg-red-500/20 text-[#DC2626] dark:text-red-400 border border-[#FECACA] dark:border-transparent'
            : !message.foundInLecture
            ? 'bg-[#FFFBEB] dark:bg-amber-500/20 text-[#D97706] dark:text-amber-400 border border-[#FDE68A] dark:border-transparent'
            : 'bg-[#EEF2FF] dark:bg-blue-500/20 text-[#2563EB] dark:text-blue-400 border border-[#C7D2FE] dark:border-transparent'
        }`}>
          {message.isError || !message.foundInLecture ? (
            <AlertCircle className="w-3.5 h-3.5" />
          ) : (
            <Sparkles className="w-3.5 h-3.5" />
          )}
        </div>
        <div className="flex-1">
          <div className={`text-xs sm:text-sm leading-relaxed ${
            message.isError
              ? 'text-[#B91C1C] dark:text-red-300'
              : !message.foundInLecture
              ? 'text-[#475569] dark:text-amber-200 font-medium'
              : 'text-[#172033] dark:text-slate-200'
          }`}>
            {formatMessageContent(message.text, onSeek, evidence?.videoId ?? videoId)}
          </div>
        </div>
      </div>

      {evidence && (
        <div className="pl-8">
          <EvidenceCard
            evidence={evidence}
            sources={message.sources || []}
            onSeek={onSeek}
          />
        </div>
      )}

      {message.teacherExplanation && (
        <div className="pl-8">
          <div className="bg-[#F8FAFC] dark:bg-[#151c30] border border-[#E2E8F0] dark:border-slate-800/90 rounded-xl p-3 space-y-1.5 shadow-sm">
            <div className="flex items-center gap-2 text-[#2563EB] dark:text-indigo-400 font-semibold text-xs">
              <BookOpen className="w-3.5 h-3.5" />
              <span>Teacher's Explanation</span>
            </div>
            <p className="text-xs text-[#475569] dark:text-slate-300 leading-relaxed">
              {message.teacherExplanation}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
