import React, { useState, useEffect } from 'react';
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
  ChevronRight
} from 'lucide-react';
import { fetchConversations, deleteConversation, fetchVideos } from '../services/api';

export default function HistoryPage({ onSelectTab }) {
  const [conversations, setConversations] = useState([]);
  const [videos, setVideos] = useState([]);
  const [selectedVideoFilter, setSelectedVideoFilter] = useState('');
  const [selectedConv, setSelectedConv] = useState(null);
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState(null);
  const [error, setError] = useState(null);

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
      if (convs && convs.length > 0 && !selectedConv) {
        setSelectedConv(convs[0]);
      } else if (convs && convs.length > 0 && selectedConv) {
        const found = convs.find((c) => c.id === selectedConv.id);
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
    loadData();
  }, [selectedVideoFilter]);

  const handleDelete = async (convId, e) => {
    e.stopPropagation();
    if (!window.confirm('Delete this conversation history?')) return;
    setDeletingId(convId);
    try {
      await deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (selectedConv?.id === convId) {
        setSelectedConv(null);
      }
    } catch (err) {
      setError(err.message || 'Failed to delete conversation');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="p-6 max-w-[1400px] mx-auto space-y-6">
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
              Review saved questions, AI explanations, and evidence citations across lectures.
            </p>
          </div>
        </div>

        {/* Video Filter */}
        <div className="flex items-center gap-2.5">
          <select
            value={selectedVideoFilter}
            onChange={(e) => setSelectedVideoFilter(e.target.value)}
            className="bg-[#151c30] border border-slate-700 text-slate-200 text-xs rounded-xl px-3 py-2 outline-none focus:border-indigo-500"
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
          {/* Threads List (4 cols) */}
          <div className="lg:col-span-5 space-y-2.5 max-h-[700px] overflow-y-auto pr-1">
            {conversations.map((c) => {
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
                      ? 'bg-[#151c32] border-indigo-500/80 text-white shadow-md'
                      : 'bg-[#121827] border-slate-800/80 text-slate-300 hover:bg-[#151d30]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <h4 className="text-xs font-semibold leading-snug truncate flex-1">
                      {c.title}
                    </h4>
                    <button
                      type="button"
                      onClick={(e) => handleDelete(c.id, e)}
                      disabled={deletingId === c.id}
                      className="p-1 rounded text-slate-500 hover:text-red-400 hover:bg-slate-800 transition"
                      title="Delete thread"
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

          {/* Messages Detail (7 cols) */}
          <div className="lg:col-span-7 bg-[#121827] border border-slate-800/80 rounded-2xl p-5 shadow-xl flex flex-col min-h-[500px]">
            {selectedConv ? (
              <>
                <div className="pb-3 border-b border-slate-800/80 flex items-center justify-between">
                  <div>
                    <h3 className="font-bold text-white text-sm">{selectedConv.title}</h3>
                    <p className="text-[11px] text-slate-400 font-mono mt-0.5">
                      Session ID #{selectedConv.id} · Video #{selectedConv.video_id}
                    </p>
                  </div>
                  <span className="text-xs px-2.5 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/30 text-indigo-300 font-medium">
                    {selectedConv.messages?.length || 0} Exchanged
                  </span>
                </div>

                <div className="flex-1 overflow-y-auto space-y-4 py-4 max-h-[600px] pr-1">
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
                                ? 'bg-indigo-600 text-white rounded-tr-none'
                                : 'bg-[#151c30] border border-slate-800 text-slate-200 rounded-tl-none space-y-2'
                            }`}
                          >
                            <p className="select-text whitespace-pre-wrap">{m.text}</p>

                            {/* Evidence citation attached to message */}
                            {m.evidence_timestamp && (
                              <div className="pt-1.5 border-t border-slate-700/60 text-[11px] flex items-center gap-1.5 text-emerald-400 font-medium">
                                <Clock className="w-3 h-3 shrink-0" />
                                <span>Lecture Citation: [{m.evidence_timestamp}]</span>
                              </div>
                            )}

                            {m.evidence_text && (
                              <p className="text-[11px] text-slate-400 italic bg-black/30 p-2 rounded-lg border border-slate-800/80">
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
    </div>
  );
}
