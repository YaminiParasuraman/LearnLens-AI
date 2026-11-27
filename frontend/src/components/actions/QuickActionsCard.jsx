import React, { useState } from 'react';
import { Zap, FileText, Trophy, BookOpen, Download, Loader2, Check, AlertCircle } from 'lucide-react';
import { generateNotes, generateQuizzes, downloadNotes } from '../../services/api';

export default function QuickActionsCard({ videoId, onNavigate, onActionComplete }) {
  const [loadingAction, setLoadingAction] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [error, setError] = useState(null);

  const showNotification = (msg) => {
    setError(null);
    setFeedback(msg);
    setTimeout(() => setFeedback(null), 3000);
  };

  const showError = (msg) => {
    setFeedback(null);
    setError(msg);
    setTimeout(() => setError(null), 4000);
  };

  const handleAction = async (actionId) => {
    if (loadingAction) return;
    if (!videoId && actionId !== 'notes_view') {
      showError('Please select a video first.');
      return;
    }

    if (actionId === 'notes') {
      setLoadingAction('notes');
      try {
        await generateNotes(videoId);
        showNotification('Study notes generated!');
        if (onActionComplete) onActionComplete('notes');
      } catch (err) {
        showError(err.message || 'Failed to generate notes');
      } finally {
        setLoadingAction(null);
      }
    } else if (actionId === 'quiz') {
      setLoadingAction('quiz');
      try {
        await generateQuizzes(videoId, 4);
        showNotification('Quiz MCQs generated!');
        if (onActionComplete) onActionComplete('quiz');
      } catch (err) {
        showError(err.message || 'Failed to generate quiz');
      } finally {
        setLoadingAction(null);
      }
    } else if (actionId === 'download') {
      setLoadingAction('download');
      try {
        await downloadNotes(videoId, `Study_Notes_Video_${videoId}.md`);
        showNotification('Notes downloaded (.md)!');
      } catch (err) {
        showError(err.message || 'Download failed');
      } finally {
        setLoadingAction(null);
      }
    } else if (actionId === 'notes_view') {
      if (onNavigate) onNavigate('notes');
    }
  };

  return (
    <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-4 shadow-lg flex flex-col justify-between h-full">
      {/* Header */}
      <div>
        <div className="flex items-center justify-between pb-3 border-b border-slate-800/80">
          <div className="flex items-center gap-2">
            <div className="text-indigo-400">
              <Zap className="w-4 h-4 fill-current" />
            </div>
            <h3 className="font-semibold text-white text-sm tracking-wide">Quick Actions</h3>
          </div>
          {feedback && (
            <span className="text-[11px] text-emerald-400 font-medium inline-flex items-center gap-1">
              <Check className="w-3.5 h-3.5 shrink-0" />
              {feedback}
            </span>
          )}
        </div>

        {error && (
          <div className="mt-2.5 p-2 bg-red-500/10 border border-red-500/30 rounded-xl text-[11px] text-red-400 flex items-center gap-1.5">
            <AlertCircle className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">{error}</span>
          </div>
        )}

        {/* 2x2 Action Buttons Grid */}
        <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          {/* Primary 1: Generate Notes */}
          <button
            type="button"
            onClick={() => handleAction('notes')}
            disabled={loadingAction !== null || !videoId}
            className="h-11 px-3 rounded-xl flex items-center gap-2 text-white text-xs font-semibold transition-all duration-150 bg-indigo-600 hover:bg-indigo-500 border border-indigo-500/40 shadow-sm cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loadingAction === 'notes' ? (
              <Loader2 className="w-4 h-4 shrink-0 animate-spin" />
            ) : (
              <FileText className="w-4 h-4 shrink-0" />
            )}
            <span className="truncate">Generate Notes</span>
          </button>

          {/* Primary 2: Create Quiz */}
          <button
            type="button"
            onClick={() => handleAction('quiz')}
            disabled={loadingAction !== null || !videoId}
            className="h-11 px-3 rounded-xl flex items-center gap-2 text-white text-xs font-semibold transition-all duration-150 bg-indigo-600 hover:bg-indigo-500 border border-indigo-500/40 shadow-sm cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loadingAction === 'quiz' ? (
              <Loader2 className="w-4 h-4 shrink-0 animate-spin" />
            ) : (
              <Trophy className="w-4 h-4 shrink-0" />
            )}
            <span className="truncate">Create Quiz</span>
          </button>

          {/* Secondary 1: View Notes */}
          <button
            type="button"
            onClick={() => handleAction('notes_view')}
            disabled={loadingAction !== null}
            className="h-11 px-3 rounded-xl flex items-center gap-2 text-slate-200 text-xs font-semibold transition-all duration-150 bg-[#151c30] hover:bg-[#1b243d] border border-slate-700/80 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <BookOpen className="w-4 h-4 shrink-0 text-slate-400" />
            <span className="truncate">View Notes</span>
          </button>

          {/* Secondary 2: Download Notes */}
          <button
            type="button"
            onClick={() => handleAction('download')}
            disabled={loadingAction !== null || !videoId}
            className="h-11 px-3 rounded-xl flex items-center gap-2 text-slate-200 text-xs font-semibold transition-all duration-150 bg-[#151c30] hover:bg-[#1b243d] border border-slate-700/80 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loadingAction === 'download' ? (
              <Loader2 className="w-4 h-4 shrink-0 animate-spin" />
            ) : (
              <Download className="w-4 h-4 shrink-0 text-slate-400" />
            )}
            <span className="truncate">Download Notes</span>
          </button>
        </div>
      </div>

      <div className="mt-3 pt-2 text-[10px] text-slate-500 text-center">
        1-click lecture processing &amp; exports
      </div>
    </div>
  );
}
