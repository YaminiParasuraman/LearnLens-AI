import React, { useState } from 'react';
import { Zap, FileText, Trophy, Clock, Download, Loader2, Check } from 'lucide-react';
import { generateNotes, generateQuizzes, downloadNotes } from '../../services/api';

export default function QuickActionsCard({ videoId, onNavigate, onActionComplete }) {
  const [loadingAction, setLoadingAction] = useState(null);
  const [feedback, setFeedback] = useState(null);

  const showNotification = (msg) => {
    setFeedback(msg);
    setTimeout(() => setFeedback(null), 3000);
  };

  const handleAction = async (actionId) => {
    if (!videoId && actionId !== 'history') {
      showNotification('Please select a video first.');
      return;
    }

    if (actionId === 'notes') {
      setLoadingAction('notes');
      try {
        await generateNotes(videoId);
        showNotification('5-section study notes generated!');
        if (onActionComplete) onActionComplete('notes');
      } catch (err) {
        showNotification('Error: ' + err.message);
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
        showNotification('Error: ' + err.message);
      } finally {
        setLoadingAction(null);
      }
    } else if (actionId === 'download') {
      setLoadingAction('download');
      try {
        await downloadNotes(videoId, `Study_Notes_Video_${videoId}.md`);
        showNotification('Notes downloaded (.md)!');
      } catch (err) {
        showNotification('Download error: ' + err.message);
      } finally {
        setLoadingAction(null);
      }
    } else if (actionId === 'history') {
      if (onNavigate) onNavigate('history');
    }
  };

  return (
    <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-4 shadow-lg flex flex-col justify-between">
      {/* Header */}
      <div>
        <div className="flex items-center justify-between pb-3 border-b border-slate-800/80">
          <div className="flex items-center gap-2">
            <div className="text-blue-400">
              <Zap className="w-4 h-4 fill-current" />
            </div>
            <h3 className="font-semibold text-white text-sm tracking-wide">Quick Actions</h3>
          </div>
          {feedback && (
            <span className="text-[10px] text-emerald-400 font-medium inline-flex items-center gap-1 animate-pulse">
              <Check className="w-3 h-3" />
              {feedback}
            </span>
          )}
        </div>

        {/* 2x2 Action Buttons Grid */}
        <div className="mt-3 grid grid-cols-2 gap-2.5">
          {/* 1. Generate Notes */}
          <button
            type="button"
            onClick={() => handleAction('notes')}
            disabled={loadingAction !== null}
            className="p-3 rounded-xl flex items-center gap-2 text-white text-xs font-semibold shadow-md transition-all duration-100 active:scale-95 bg-blue-600 hover:bg-blue-500 shadow-blue-600/30 disabled:opacity-50"
          >
            {loadingAction === 'notes' ? (
              <Loader2 className="w-4 h-4 shrink-0 animate-spin" />
            ) : (
              <FileText className="w-4 h-4 shrink-0" />
            )}
            <span className="truncate">Generate Notes</span>
          </button>

          {/* 2. Create Quiz */}
          <button
            type="button"
            onClick={() => handleAction('quiz')}
            disabled={loadingAction !== null}
            className="p-3 rounded-xl flex items-center gap-2 text-white text-xs font-semibold shadow-md transition-all duration-100 active:scale-95 bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/30 disabled:opacity-50"
          >
            {loadingAction === 'quiz' ? (
              <Loader2 className="w-4 h-4 shrink-0 animate-spin" />
            ) : (
              <Trophy className="w-4 h-4 shrink-0" />
            )}
            <span className="truncate">Create Quiz</span>
          </button>

          {/* 3. View History / Full Study Hub */}
          <button
            type="button"
            onClick={() => handleAction('history')}
            className="p-3 rounded-xl flex items-center gap-2 text-white text-xs font-semibold shadow-md transition-all duration-100 active:scale-95 bg-indigo-600 hover:bg-indigo-500 shadow-indigo-600/30"
          >
            <Clock className="w-4 h-4 shrink-0" />
            <span className="truncate">View Notes</span>
          </button>

          {/* 4. Download Notes */}
          <button
            type="button"
            onClick={() => handleAction('download')}
            disabled={loadingAction !== null}
            className="p-3 rounded-xl flex items-center gap-2 text-white text-xs font-semibold shadow-md transition-all duration-100 active:scale-95 bg-amber-600 hover:bg-amber-500 shadow-amber-600/30 disabled:opacity-50"
          >
            {loadingAction === 'download' ? (
              <Loader2 className="w-4 h-4 shrink-0 animate-spin" />
            ) : (
              <Download className="w-4 h-4 shrink-0" />
            )}
            <span className="truncate">Download Notes</span>
          </button>
        </div>
      </div>

      <div className="mt-3 pt-2 text-[10px] text-slate-500 text-center">
        ⚡ 1-click lecture processing & exports
      </div>
    </div>
  );
}
