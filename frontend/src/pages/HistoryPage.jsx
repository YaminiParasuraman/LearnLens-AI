import React, { useState, useEffect, useRef } from 'react';
import {
  MessageSquare,
  Clock,
  ArrowLeft,
  Trash2,
  Loader2,
  Bot,
  User,
  Film,
  Sparkles,
  ChevronRight,
  Search,
  X
} from 'lucide-react';
import {
  fetchConversations,
  deleteConversation,
  fetchVideos,
  subscribeToDataChanges
} from '../services/api';

export default function HistoryPage({ onSelectTab }) {
  const [conversations, setConversations] = useState([]);
  const [videos, setVideos] = useState([]);
  const [selectedVideoFilter, setSelectedVideoFilter] = useState('');
  const [selectedConv, setSelectedConv] = useState(null);
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState(null);
  const [convToDelete, setConvToDelete] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [error, setError] = useState(null);
  const selectedConvRef = useRef(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [convs, vids] = await Promise.all([
        fetchConversations(selectedVideoFilter ? Number(selectedVideoFilter) : null),
        fetchVideos()
      ]);
      setConversations(convs || []);
      setVideos(vids || []);
      if (convs && convs.length > 0 && !selectedConvRef.current) {
        setSelectedConv(convs[0]);
      } else if (convs && convs.length > 0 && selectedConvRef.current) {
        const found = convs.find((c) => c.id === selectedConvRef.current.id);
        setSelectedConv(found || convs[0]);
      } else {
        setSelectedConv(null);
      }
    } catch (err) {
      setError(err.message || 'Failed to load conversation history');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    selectedConvRef.current = selectedConv;
  }, [selectedConv]);

  useEffect(() => {
    loadData();
    const unsubscribe = subscribeToDataChanges(
      ['videos', 'conversations'],
      loadData
    );
    return unsubscribe;
  }, [selectedVideoFilter]);

  const handleConfirmDelete = async () => {
    if (!convToDelete || deletingId) return;
    const convId = convToDelete.id;
    setDeletingId(convId);
    try {
      await deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (selectedConv?.id === convId) {
        setSelectedConv(null);
      }
      setConvToDelete(null);
    } catch (err) {
      setError(err.message || 'Failed to delete conversation');
      setConvToDelete(null);
    } finally {
      setDeletingId(null);
    }
  };

  const filteredConversations = searchQuery.trim()
    ? conversations.filter((c) => {
        const q = searchQuery.toLowerCase();
        const titleMatch = (c.title || '').toLowerCase().includes(q);
        const msgMatch = (c.messages || []).some((m) => (m.text || '').toLowerCase().includes(q));
        return titleMatch || msgMatch;
      })
    : conversations;

  const selectedVideoTitle = selectedConv
    ? videos.find((v) => v.id === selectedConv.video_id)?.title
    : null;

  return (
    <div className="p-4 md:p-6 max-w-[1400px] mx-auto space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-[#121827] border border-slate-800/80 rounded-2xl p-5 shadow-lg">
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
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
              <h2 className="text-lg font-bold text-white tracking-wide">Conversation History</h2>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Review saved questions, AI explanations and lecture-grounded evidence across your videos.
            </p>
          </div>
        </div>

        {/* Video Filter */}
        <div className="flex items-center gap-2.5">
          <select
            value={selectedVideoFilter}
            onChange={(e) => setSelectedVideoFilter(e.target.value)}
            className="bg-[#151c30] border border-slate-700 text-slate-200 text-xs rounded-xl px-3 py-2 outline-none focus:border-indigo-500 max-w-full"
          >
            <option value="">All Lecture Videos ({videos.length})</option>
            {videos.map((v) => (
              <option key={v.id} value={v.id}>
                {v.title}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-xs text-red-400">
          {error}
        </div>
      )}

      {/* Main Split: Left = Conversation Threads List, Right = Conversation Messages Details */}
      {loading ? (
        <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-16 flex flex-col items-center justify-center text-slate-400">
          <Loader2 className="w-8 h-8 animate-spin text-emerald-500 mb-3" />
          <p className="text-sm">Loading conversations...</p>
        </div>
      ) : conversations.length === 0 ? (
        <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-16 text-center space-y-3">
          <MessageSquare className="w-12 h-12 text-slate-600 mx-auto" />
          <h3 className="text-base font-semibold text-white">No Conversations Found</h3>
          <p className="text-xs text-slate-400 max-w-sm mx-auto">
            Ask questions to the AI Learning Assistant on the Dashboard to start building your study discussion history.
          </p>
          <button
            type="button"
            onClick={() => onSelectTab && onSelectTab('dashboard')}
            className="px-4 py-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 text-white text-xs font-semibold rounded-xl shadow-md transition"
          >
            Go to AI Assistant
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Threads List (5 cols) */}
          <div className="lg:col-span-5 flex flex-col gap-3 max-h-[calc(100vh-220px)]">
            {/* Search conversations */}
            <div className="relative shrink-0">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search conversations..."
                aria-label="Search conversations"
                className="w-full bg-[#121827] border border-slate-800 text-xs text-slate-200 placeholder-slate-500 rounded-xl pl-8 pr-8 py-2 focus:outline-none focus:border-indigo-500 transition"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery('')}
                  aria-label="Clear conversation search"
                  className="absolute right-2.5 top-2 text-slate-500 hover:text-slate-300 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <div className="space-y-2.5 overflow-y-auto pr-1 flex-1 min-h-0">
            {filteredConversations.map((c) => {
              const isSelected = selectedConv?.id === c.id;
              const dateStr = new Date(c.created_at).toLocaleDateString(undefined, {
                month: 'short',
                day: 'numeric',
                hour: '2-digit',
                minute: '2-digit'
              });
              const msgCount = c.messages?.length || 0;

              return (
                <div
                  key={c.id}
                  onClick={() => setSelectedConv(c)}
                  className={`p-3.5 rounded-xl border cursor-pointer transition-all ${
                    isSelected
                      ? 'bg-[#EEF2FF] dark:bg-[#151c32] border-[#C7D2FE] dark:border-indigo-500/80 text-[#3730A3] dark:text-white shadow-sm dark:shadow-md'
                      : 'bg-white dark:bg-[#121827] border-[#E2E8F0] dark:border-slate-800/80 text-[#172033] dark:text-slate-300 hover:bg-[#F8FAFC] dark:hover:bg-[#151d30]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <h4 className="text-xs font-semibold leading-snug truncate flex-1">
                      {c.title}
                    </h4>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setConvToDelete(c);
                      }}
                      disabled={deletingId === c.id}
                      className="p-1 rounded text-slate-500 hover:text-red-400 hover:bg-slate-800 transition cursor-pointer"
                      title="Delete thread"
                      aria-label="Delete conversation"
                    >
                      {deletingId === c.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>

                  <div className="flex items-center justify-between text-[10px] text-slate-500 mt-2 font-mono">
                    <span className="flex items-center gap-1">
                      <Clock className="w-3 h-3 text-slate-400" />
                      {dateStr}
                    </span>
                    <span className="px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-400 font-sans">
                      {msgCount} messages
                    </span>
                  </div>
                </div>
              );
            })}
            </div>
          </div>

          {/* Messages Detail (7 cols) */}
          <div className="lg:col-span-7 bg-[#121827] border border-slate-800/80 rounded-2xl p-5 shadow-xl flex flex-col max-h-[calc(100vh-220px)] min-h-[420px]">
            {selectedConv ? (
              <>
                <div className="pb-3 border-b border-slate-800/80 flex items-center justify-between gap-3 shrink-0">
                  <div className="min-w-0">
                    <h3 className="font-bold text-white text-sm truncate">{selectedConv.title}</h3>
                    <p className="text-[11px] text-slate-400 mt-0.5 truncate">
                      {selectedVideoTitle ? `${selectedVideoTitle} · ` : ''}Session #{selectedConv.id}
                    </p>
                  </div>
                  <span className="text-xs px-2.5 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/30 text-indigo-300 font-medium shrink-0">
                    {selectedConv.messages?.length || 0} Exchanged
                  </span>
                </div>

                <div className="flex-1 overflow-y-auto space-y-4 py-4 min-h-0 pr-1">
                  {selectedConv.messages && selectedConv.messages.length > 0 ? (
                    selectedConv.messages.map((m) => {
                      const isUser = m.sender === 'user';
                      return (
                        <div
                          key={m.id}
                          className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
                        >
                          <div
                            className={`w-7 h-7 rounded-xl flex items-center justify-center shrink-0 text-white text-xs ${
                              isUser
                                ? 'bg-gradient-to-tr from-purple-600 to-indigo-600 shadow-md shadow-indigo-600/30'
                                : 'bg-gradient-to-tr from-blue-600 to-cyan-500 shadow-md shadow-blue-600/30'
                            }`}
                          >
                            {isUser ? <User className="w-3.5 h-3.5" /> : <Bot className="w-3.5 h-3.5" />}
                          </div>

                          <div
                            className={`max-w-[85%] rounded-2xl p-3 text-xs leading-relaxed ${
                              isUser
                                ? 'bg-[#EEF2FF] dark:bg-indigo-600 text-[#3730A3] dark:text-white border border-[#C7D2FE] dark:border-transparent rounded-tr-none font-medium'
                                : 'bg-[#F8FAFC] dark:bg-[#151c30] border border-[#E2E8F0] dark:border-slate-800 text-[#172033] dark:text-slate-200 rounded-tl-none space-y-2'
                            }`}
                          >
                            <p className="select-text whitespace-pre-wrap">{m.text}</p>

                            {/* Evidence citation attached to message */}
                            {m.evidence_timestamp && (
                              <div className="pt-1.5 border-t border-[#E2E8F0] dark:border-slate-700/60 text-[11px] flex items-center gap-1.5 text-[#047857] dark:text-emerald-400 font-medium">
                                <Clock className="w-3 h-3 shrink-0" />
                                <span>Lecture Citation: [{m.evidence_timestamp}]</span>
                              </div>
                            )}

                            {m.evidence_text && (
                              <p className="text-[11px] text-[#475569] dark:text-slate-400 italic bg-white dark:bg-black/30 p-2 rounded-lg border border-[#E2E8F0] dark:border-slate-800/80">
                                "{m.evidence_text}"
                              </p>
                            )}
                          </div>
                        </div>
                      );
                    })
                  ) : (
                    <p className="text-xs text-slate-500 text-center py-10">
                      No messages recorded in this conversation.
                    </p>
                  )}
                </div>
              </>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center text-slate-500 py-16">
                <MessageSquare className="w-8 h-8 mb-2 opacity-50" />
                <p className="text-xs">Select a conversation thread from the left to view messages.</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {convToDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Delete Conversation"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
        >
          <div className="bg-[#121827] border border-slate-700/80 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-red-500/15 border border-red-500/30 flex items-center justify-center text-red-400 shrink-0">
                <Trash2 className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <h3 className="text-base font-semibold text-white">Delete Conversation</h3>
                <p className="text-sm text-slate-300 mt-1">
                  Are you sure you want to delete this conversation?
                </p>
                <p className="text-xs text-slate-400 mt-1 truncate">
                  {convToDelete.title}
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setConvToDelete(null)}
                disabled={Boolean(deletingId)}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 border border-slate-700 transition cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={Boolean(deletingId)}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-white bg-red-600 hover:bg-red-500 transition cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
              >
                {deletingId ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <span>Delete</span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
