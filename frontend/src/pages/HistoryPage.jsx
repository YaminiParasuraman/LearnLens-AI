import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  MessageSquare,
  Clock,
  ArrowLeft,
  Trash2,
  Loader2,
  Bot,
  User,
  Film,
  Search,
  X,
  MoreVertical,
  Pencil,
  Send,
  Check,
  ChevronDown,
} from 'lucide-react';
import {
  fetchConversations,
  deleteConversation,
  fetchVideos,
  sendChatMessage,
  subscribeToDataChanges,
} from '../services/api';

function formatMessageContent(text) {
  if (!text) return null;
  const parts = String(text).split(/(```[\s\S]*?```)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('```') && part.endsWith('```')) {
      const code = part.replace(/^```[^\n]*\n?/, '').replace(/```$/, '');
      return (
        <pre
          key={idx}
          className="my-2 p-3 rounded-xl bg-[#F8FAFC] dark:bg-[#090d16] border border-[#E2E8F0] dark:border-slate-800 text-[11px] font-mono text-[#172033] dark:text-slate-200 overflow-x-auto leading-relaxed"
        >
          <code>{code}</code>
        </pre>
      );
    }
    return (
      <p key={idx} className="whitespace-pre-wrap leading-relaxed break-words">
        {part}
      </p>
    );
  });
}

function getDisplayTitle(conv, customTitles) {
  if (customTitles[conv.id]) return customTitles[conv.id];
  const raw = (conv.title || '').trim();
  const isGeneric = !raw || /^chat on /i.test(raw) || /^conversation\s*#?\d*$/i.test(raw);
  if (isGeneric && Array.isArray(conv.messages)) {
    const firstUser = conv.messages.find((m) => m.sender === 'user' && m.text?.trim());
    if (firstUser) {
      const snippet = firstUser.text.trim().replace(/\s+/g, ' ');
      return snippet.length > 52 ? `${snippet.slice(0, 52)}…` : snippet;
    }
  }
  return raw || `Session #${conv.id}`;
}

export default function HistoryPage({ onSelectTab }) {
  const [conversations, setConversations] = useState([]);
  const [videos, setVideos] = useState([]);
  const [selectedVideoFilter, setSelectedVideoFilter] = useState('');
  const [selectedConv, setSelectedConv] = useState(null);
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState(null);
  const [convToDelete, setConvToDelete] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('recent');
  const [openMenuId, setOpenMenuId] = useState(null);
  const [headerMenuOpen, setHeaderMenuOpen] = useState(false);
  const [renamingId, setRenamingId] = useState(null);
  const [renameValue, setRenameValue] = useState('');
  const [customTitles, setCustomTitles] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('learnlens_conv_titles') || '{}');
    } catch {
      return {};
    }
  });
  const [mobileShowChat, setMobileShowChat] = useState(false);
  const [replyInput, setReplyInput] = useState('');
  const [sending, setSending] = useState(false);
  const [statusNote, setStatusNote] = useState(null);

  const selectedConvRef = useRef(null);
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);

  const loadData = async () => {
    setLoading(true);
    setStatusNote(null);
    try {
      const [convs, vids] = await Promise.all([
        fetchConversations(selectedVideoFilter ? Number(selectedVideoFilter) : null),
        fetchVideos(),
      ]);
      const convList = convs || [];
      setConversations(convList);
      setVideos(vids || []);
      if (convList.length > 0 && !selectedConvRef.current) {
        setSelectedConv(convList[0]);
      } else if (convList.length > 0 && selectedConvRef.current) {
        const found = convList.find((c) => c.id === selectedConvRef.current.id);
        setSelectedConv(found || convList[0]);
      } else {
        setSelectedConv(null);
      }
    } catch (err) {
      console.error('Failed to load conversation history:', err);
      setStatusNote('Unable to load conversations right now.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    selectedConvRef.current = selectedConv;
  }, [selectedConv]);

  useEffect(() => {
    loadData();
    const unsubscribe = subscribeToDataChanges(['videos', 'conversations'], loadData);
    return unsubscribe;
  }, [selectedVideoFilter]);

  useEffect(() => {
    const closeMenus = () => {
      setOpenMenuId(null);
      setHeaderMenuOpen(false);
    };
    document.addEventListener('click', closeMenus);
    return () => document.removeEventListener('click', closeMenus);
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [selectedConv?.id, selectedConv?.messages?.length]);

  const videoTitleMap = useMemo(() => {
    const map = {};
    videos.forEach((v) => {
      map[v.id] = v.title;
    });
    return map;
  }, [videos]);

  const handleConfirmDelete = async () => {
    if (!convToDelete || deletingId) return;
    const convId = convToDelete.id;
    setDeletingId(convId);
    try {
      await deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (selectedConv?.id === convId) {
        setSelectedConv(null);
        setMobileShowChat(false);
      }
      setConvToDelete(null);
    } catch (err) {
      console.error('Failed to delete conversation:', err);
      setStatusNote('Unable to delete conversation right now.');
      setConvToDelete(null);
    } finally {
      setDeletingId(null);
    }
  };

  const startRename = (conv) => {
    setRenamingId(conv.id);
    setRenameValue(getDisplayTitle(conv, customTitles));
    setOpenMenuId(null);
    setHeaderMenuOpen(false);
  };

  const commitRename = (convId) => {
    const trimmed = renameValue.trim();
    if (trimmed) {
      const next = { ...customTitles, [convId]: trimmed };
      setCustomTitles(next);
      try {
        localStorage.setItem('learnlens_conv_titles', JSON.stringify(next));
      } catch {}
    }
    setRenamingId(null);
    setRenameValue('');
  };

  const handleSendFollowUp = async () => {
    const q = replyInput.trim();
    if (!q || !selectedConv?.video_id || sending) return;

    const optimisticUser = {
      id: `u-${Date.now()}`,
      sender: 'user',
      text: q,
    };

    setSelectedConv((prev) =>
      prev ? { ...prev, messages: [...(prev.messages || []), optimisticUser] } : prev
    );
    setReplyInput('');
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
    setSending(true);
    setStatusNote(null);

    try {
      const res = await sendChatMessage({
        video_id: selectedConv.video_id,
        question: q,
        top_k: 5,
        conversation_id: selectedConv.id,
      });

      const aiMsg = {
        id: res?.message_id || `ai-${Date.now()}`,
        sender: 'assistant',
        text: res?.answer || 'No response received.',
        evidence_timestamp: res?.timestamp || null,
        evidence_text: res?.evidence || null,
      };

      setSelectedConv((prev) =>
        prev ? { ...prev, messages: [...(prev.messages || []), aiMsg] } : prev
      );
      setConversations((prev) =>
        prev.map((c) =>
          c.id === selectedConv.id
            ? { ...c, messages: [...(c.messages || []), optimisticUser, aiMsg] }
            : c
        )
      );
    } catch (err) {
      console.error('Follow-up chat failed:', err);
      setStatusNote('Unable to send message right now. Please try again.');
    } finally {
      setSending(false);
    }
  };

  const filteredConversations = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = q
      ? conversations.filter((c) => {
          const title = getDisplayTitle(c, customTitles).toLowerCase();
          const videoName = (videoTitleMap[c.video_id] || '').toLowerCase();
          const msgMatch = (c.messages || []).some((m) =>
            (m.text || '').toLowerCase().includes(q)
          );
          return title.includes(q) || videoName.includes(q) || msgMatch;
        })
      : [...conversations];

    list.sort((a, b) => {
      if (sortBy === 'oldest') {
        return new Date(a.created_at) - new Date(b.created_at);
      }
      if (sortBy === 'messages') {
        return (b.messages?.length || 0) - (a.messages?.length || 0);
      }
      return new Date(b.created_at) - new Date(a.created_at);
    });
    return list;
  }, [conversations, searchQuery, sortBy, customTitles, videoTitleMap]);

  const selectedVideoTitle = selectedConv ? videoTitleMap[selectedConv.video_id] : null;

  return (
    <div className="h-[calc(100dvh-4rem)] flex flex-col bg-[#F6F8FC] dark:bg-[#0b0f19] text-[#172033] dark:text-slate-100 overflow-hidden">
      {/* Top Bar */}
      <div className="shrink-0 bg-white dark:bg-[#0d121f] border-b border-[#E2E8F0] dark:border-slate-800/80 px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => onSelectTab && onSelectTab('dashboard')}
            className="p-2 rounded-xl bg-[#F8FAFC] dark:bg-slate-800/80 hover:bg-[#F1F5F9] dark:hover:bg-slate-700 text-[#475569] dark:text-slate-300 border border-[#E2E8F0] dark:border-slate-700/60 transition cursor-pointer"
            title="Back to Dashboard"
            aria-label="Back to Dashboard"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div className="min-w-0">
            <h1 className="text-base sm:text-lg font-semibold text-[#172033] dark:text-white tracking-tight truncate">
              Conversation History
            </h1>
            <p className="text-xs text-[#64748B] dark:text-slate-400 truncate">
              Review and continue your lecture discussions
            </p>
          </div>
        </div>

        {/* Video Filter */}
        <div className="flex items-center gap-2">
          <div className="relative">
            <select
              value={selectedVideoFilter}
              onChange={(e) => setSelectedVideoFilter(e.target.value)}
              aria-label="Filter by lecture video"
              className="appearance-none bg-[#F8FAFC] dark:bg-[#151c30] border border-[#CBD5E1] dark:border-slate-700 text-[#172033] dark:text-slate-200 text-xs font-medium rounded-xl pl-3 pr-8 py-2 outline-none focus:border-indigo-500 max-w-[220px] sm:max-w-[260px] truncate cursor-pointer"
            >
              <option value="">All Lectures ({videos.length})</option>
              {videos.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.title}
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-[#64748B] dark:text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>
      </div>

      {/* Main Split Workspace */}
      {loading ? (
        <div className="flex-1 flex flex-col items-center justify-center text-[#64748B] dark:text-slate-400 gap-3">
          <Loader2 className="w-7 h-7 animate-spin text-indigo-600 dark:text-indigo-400" />
          <p className="text-xs font-medium">Loading conversations…</p>
        </div>
      ) : conversations.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
          <div className="w-12 h-12 rounded-2xl bg-[#EEF2FF] dark:bg-indigo-500/15 border border-[#C7D2FE] dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400 mb-4">
            <MessageSquare className="w-6 h-6" />
          </div>
          <h2 className="text-base font-semibold text-[#172033] dark:text-white">
            No Conversations Yet
          </h2>
          <p className="text-xs text-[#64748B] dark:text-slate-400 max-w-sm mt-1.5 mb-5 leading-relaxed">
            Ask questions in the AI Learning Assistant to start building your study discussion history.
          </p>
          <button
            type="button"
            onClick={() => onSelectTab && onSelectTab('dashboard')}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold rounded-xl shadow-sm transition cursor-pointer"
          >
            Go to Dashboard
          </button>
        </div>
      ) : (
        <div className="flex-1 flex min-h-0 overflow-hidden">
          {/* Left Conversation Sidebar */}
          <aside
            className={`${
              mobileShowChat ? 'hidden lg:flex' : 'flex'
            } w-full lg:w-80 xl:w-96 flex-col bg-white dark:bg-[#0d121f] border-r border-[#E2E8F0] dark:border-slate-800/80 shrink-0 min-h-0`}
          >
            {/* Search & Sort Controls */}
            <div className="p-3 border-b border-[#E2E8F0] dark:border-slate-800/80 space-y-2.5 shrink-0">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-[#64748B] dark:text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search conversations…"
                  aria-label="Search conversations"
                  className="w-full bg-[#F8FAFC] dark:bg-[#121827] border border-[#CBD5E1] dark:border-slate-800 text-xs text-[#172033] dark:text-slate-200 placeholder-[#64748B] dark:placeholder-slate-500 rounded-xl pl-8 pr-8 py-2 focus:outline-none focus:border-indigo-500 focus:bg-white dark:focus:bg-[#121827] transition"
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery('')}
                    aria-label="Clear search"
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#64748B] hover:text-[#172033] dark:text-slate-400 dark:hover:text-white cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              <div className="flex items-center justify-between text-[11px] text-[#64748B] dark:text-slate-400">
                <span className="font-medium">
                  {filteredConversations.length}{' '}
                  {filteredConversations.length === 1 ? 'conversation' : 'conversations'}
                </span>
                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  aria-label="Sort conversations"
                  className="bg-transparent text-[11px] font-medium text-[#475569] dark:text-slate-300 focus:outline-none cursor-pointer"
                >
                  <option value="recent" className="bg-white dark:bg-[#0d121f]">Sort: Recent</option>
                  <option value="oldest" className="bg-white dark:bg-[#0d121f]">Sort: Oldest</option>
                  <option value="messages" className="bg-white dark:bg-[#0d121f]">Sort: Most Messages</option>
                </select>
              </div>
            </div>

            {/* Scrollable Thread List */}
            <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
              {filteredConversations.length === 0 ? (
                <div className="py-12 px-4 text-center">
                  <p className="text-xs font-medium text-[#475569] dark:text-slate-400">
                    No matching conversations
                  </p>
                  <p className="text-[11px] text-[#64748B] dark:text-slate-500 mt-1">
                    Try a different search term or clear filters.
                  </p>
                </div>
              ) : (
                filteredConversations.map((c) => {
                  const isSelected = selectedConv?.id === c.id;
                  const title = getDisplayTitle(c, customTitles);
                  const videoName = videoTitleMap[c.video_id];
                  const msgCount = c.messages?.length || 0;
                  const dateStr = new Date(c.created_at).toLocaleDateString(undefined, {
                    month: 'short',
                    day: 'numeric',
                  });

                  return (
                    <div
                      key={c.id}
                      onClick={() => {
                        setSelectedConv(c);
                        setMobileShowChat(true);
                      }}
                      className={`group relative p-3 rounded-xl border cursor-pointer transition-all ${
                        isSelected
                          ? 'bg-[#EEF2FF] dark:bg-[#151c32] border-[#C7D2FE] dark:border-indigo-500/60 shadow-sm'
                          : 'bg-white dark:bg-[#121827]/60 border-transparent hover:bg-[#F8FAFC] dark:hover:bg-[#151d30] hover:border-[#E2E8F0] dark:hover:border-slate-800'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        {renamingId === c.id ? (
                          <div
                            className="flex items-center gap-1 flex-1"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <input
                              type="text"
                              value={renameValue}
                              onChange={(e) => setRenameValue(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') commitRename(c.id);
                                if (e.key === 'Escape') setRenamingId(null);
                              }}
                              autoFocus
                              className="flex-1 text-xs px-2 py-1 rounded-lg bg-white dark:bg-[#0b0f19] border border-indigo-400 text-[#172033] dark:text-white focus:outline-none"
                            />
                            <button
                              type="button"
                              onClick={() => commitRename(c.id)}
                              className="p-1 text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-500/10 rounded"
                              aria-label="Save title"
                            >
                              <Check className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ) : (
                          <h3
                            className={`text-xs font-semibold leading-snug line-clamp-1 flex-1 ${
                              isSelected
                                ? 'text-[#3730A3] dark:text-white'
                                : 'text-[#172033] dark:text-slate-200'
                            }`}
                          >
                            {title}
                          </h3>
                        )}

                        {/* 3-Dot Menu */}
                        <div className="relative shrink-0" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            onClick={() => setOpenMenuId(openMenuId === c.id ? null : c.id)}
                            className="p-1 rounded-lg text-[#64748B] hover:text-[#172033] dark:text-slate-400 dark:hover:text-white hover:bg-[#E2E8F0]/60 dark:hover:bg-slate-800 opacity-70 group-hover:opacity-100 transition cursor-pointer"
                            aria-label="Conversation options"
                          >
                            <MoreVertical className="w-3.5 h-3.5" />
                          </button>
                          {openMenuId === c.id && (
                            <div className="absolute right-0 mt-1 w-36 bg-white dark:bg-[#121829] border border-[#E2E8F0] dark:border-slate-700 rounded-xl shadow-lg py-1 z-30">
                              <button
                                type="button"
                                onClick={() => startRename(c)}
                                className="w-full flex items-center gap-2 px-3 py-1.5 text-xs text-[#475569] dark:text-slate-300 hover:bg-[#F8FAFC] dark:hover:bg-slate-800 text-left cursor-pointer"
                              >
                                <Pencil className="w-3 h-3" />
                                <span>Rename</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  setConvToDelete(c);
                                }}
                                className="w-full flex items-center gap-2 px-3 py-1.5 text-xs text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/10 text-left cursor-pointer"
                              >
                                <Trash2 className="w-3 h-3" />
                                <span>Delete</span>
                              </button>
                            </div>
                          )}
                        </div>
                      </div>

                      {videoName && (
                        <p className="mt-1 text-[11px] text-[#64748B] dark:text-slate-400 flex items-center gap-1 truncate">
                          <Film className="w-3 h-3 shrink-0 text-indigo-500 dark:text-indigo-400" />
                          <span className="truncate">{videoName}</span>
                        </p>
                      )}

                      <div className="mt-2 flex items-center justify-between text-[10px] text-[#64748B] dark:text-slate-500">
                        <span className="flex items-center gap-1">
                          <Clock className="w-3 h-3" />
                          {dateStr}
                        </span>
                        <span className="px-1.5 py-0.5 rounded-md bg-[#F1F5F9] dark:bg-slate-800/80 text-[#475569] dark:text-slate-400 font-medium">
                          {msgCount} {msgCount === 1 ? 'msg' : 'msgs'}
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </aside>

          {/* Right Chat Panel */}
          <section
            className={`${
              mobileShowChat ? 'flex' : 'hidden lg:flex'
            } flex-1 flex-col min-w-0 min-h-0 bg-[#F6F8FC] dark:bg-[#0b0f19]`}
          >
            {selectedConv ? (
              <>
                {/* Chat Header */}
                <div className="shrink-0 bg-white dark:bg-[#0d121f] border-b border-[#E2E8F0] dark:border-slate-800/80 px-4 sm:px-6 py-3 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <button
                      type="button"
                      onClick={() => setMobileShowChat(false)}
                      className="lg:hidden p-1.5 -ml-1 rounded-lg text-[#475569] hover:bg-[#F1F5F9] dark:text-slate-400 dark:hover:bg-slate-800 cursor-pointer"
                      aria-label="Back to conversations"
                    >
                      <ArrowLeft className="w-4 h-4" />
                    </button>
                    <div className="min-w-0">
                      <h2 className="text-sm font-semibold text-[#172033] dark:text-white truncate">
                        {getDisplayTitle(selectedConv, customTitles)}
                      </h2>
                      <p className="text-[11px] text-[#64748B] dark:text-slate-400 truncate">
                        {selectedVideoTitle ? `${selectedVideoTitle} · ` : ''}Session #{selectedConv.id}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <span className="hidden sm:inline-flex text-[11px] px-2.5 py-1 rounded-full bg-[#EEF2FF] dark:bg-indigo-500/10 border border-[#C7D2FE] dark:border-indigo-500/30 text-[#3730A3] dark:text-indigo-300 font-medium">
                      {selectedConv.messages?.length || 0} Messages
                    </span>
                    <div className="relative" onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        onClick={() => setHeaderMenuOpen((v) => !v)}
                        className="p-2 rounded-xl text-[#64748B] hover:text-[#172033] dark:text-slate-400 dark:hover:text-white hover:bg-[#F1F5F9] dark:hover:bg-slate-800 transition cursor-pointer"
                        aria-label="Active conversation menu"
                      >
                        <MoreVertical className="w-4 h-4" />
                      </button>
                      {headerMenuOpen && (
                        <div className="absolute right-0 mt-1 w-40 bg-white dark:bg-[#121829] border border-[#E2E8F0] dark:border-slate-700 rounded-xl shadow-lg py-1 z-30">
                          <button
                            type="button"
                            onClick={() => startRename(selectedConv)}
                            className="w-full flex items-center gap-2 px-3.5 py-2 text-xs text-[#475569] dark:text-slate-300 hover:bg-[#F8FAFC] dark:hover:bg-slate-800 text-left cursor-pointer"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                            <span>Rename</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setHeaderMenuOpen(false);
                              setConvToDelete(selectedConv);
                            }}
                            className="w-full flex items-center gap-2 px-3.5 py-2 text-xs text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-500/10 text-left cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            <span>Delete</span>
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                {/* Messages Scroll Area */}
                <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-5 space-y-5">
                  <div className="max-w-3xl mx-auto space-y-5">
                    {selectedConv.messages && selectedConv.messages.length > 0 ? (
                      selectedConv.messages.map((m) => {
                        const isUser = m.sender === 'user';
                        return (
                          <div
                            key={m.id}
                            className={`flex gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
                          >
                            <div
                              className={`w-7 h-7 rounded-xl flex items-center justify-center shrink-0 text-white text-xs mt-0.5 ${
                                isUser
                                  ? 'bg-indigo-600 shadow-sm'
                                  : 'bg-[#EEF2FF] dark:bg-indigo-500/20 text-indigo-600 dark:text-indigo-400 border border-[#C7D2FE] dark:border-indigo-500/30'
                              }`}
                            >
                              {isUser ? <User className="w-3.5 h-3.5" /> : <Bot className="w-3.5 h-3.5" />}
                            </div>

                            <div
                              className={`max-w-[85%] sm:max-w-[78%] rounded-2xl px-4 py-3 text-xs sm:text-sm ${
                                isUser
                                  ? 'bg-[#EEF2FF] dark:bg-indigo-600 text-[#3730A3] dark:text-white border border-[#C7D2FE] dark:border-transparent rounded-tr-md font-medium shadow-sm'
                                  : 'bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800 text-[#172033] dark:text-slate-200 rounded-tl-md space-y-2.5 shadow-sm'
                              }`}
                            >
                              {formatMessageContent(m.text)}

                              {!isUser && m.evidence_timestamp && (
                                <div className="pt-2 border-t border-[#E2E8F0] dark:border-slate-800 text-[11px] flex items-center gap-1.5 text-[#047857] dark:text-emerald-400 font-medium">
                                  <Clock className="w-3 h-3 shrink-0" />
                                  <span>Lecture Citation: [{m.evidence_timestamp}]</span>
                                </div>
                              )}

                              {!isUser && m.evidence_text && (
                                <p className="text-[11px] text-[#475569] dark:text-slate-400 italic bg-[#F8FAFC] dark:bg-black/30 p-2.5 rounded-xl border border-[#E2E8F0] dark:border-slate-800/80 leading-relaxed">
                                  &ldquo;{m.evidence_text}&rdquo;
                                </p>
                              )}
                            </div>
                          </div>
                        );
                      })
                    ) : (
                      <p className="text-xs text-[#64748B] dark:text-slate-500 text-center py-12">
                        No messages recorded in this conversation.
                      </p>
                    )}

                    {sending && (
                      <div className="flex items-center gap-2.5 text-xs text-[#64748B] dark:text-slate-400 pl-10">
                        <Loader2 className="w-4 h-4 animate-spin text-indigo-600 dark:text-indigo-400" />
                        <span>Generating response…</span>
                      </div>
                    )}
                    <div ref={messagesEndRef} />
                  </div>
                </div>

                {/* Subtle Status Note */}
                {statusNote && (
                  <div className="px-4 sm:px-6 pb-1.5">
                    <p className="max-w-3xl mx-auto text-[11px] text-[#64748B] dark:text-slate-400">
                      {statusNote}
                    </p>
                  </div>
                )}

                {/* Fixed-Bottom Chat Input */}
                <div className="shrink-0 bg-white dark:bg-[#0d121f] border-t border-[#E2E8F0] dark:border-slate-800/80 px-4 sm:px-6 py-3">
                  <div className="max-w-3xl mx-auto flex items-end gap-2 bg-[#F8FAFC] dark:bg-[#121827] border border-[#CBD5E1] dark:border-slate-700/80 focus-within:border-indigo-500 focus-within:bg-white dark:focus-within:bg-[#121827] rounded-2xl px-3.5 py-2 transition shadow-sm">
                    <textarea
                      ref={textareaRef}
                      rows={1}
                      value={replyInput}
                      onChange={(e) => {
                        setReplyInput(e.target.value);
                        e.target.style.height = 'auto';
                        e.target.style.height = `${Math.min(e.target.scrollHeight, 128)}px`;
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && !e.shiftKey) {
                          e.preventDefault();
                          handleSendFollowUp();
                        }
                      }}
                      placeholder="Continue this conversation… (Enter to send, Shift+Enter for new line)"
                      disabled={sending || !selectedConv?.video_id}
                      className="flex-1 bg-transparent text-xs sm:text-sm text-[#172033] dark:text-white placeholder-[#64748B] dark:placeholder-slate-500 resize-none focus:outline-none max-h-32 py-1 leading-snug"
                    />
                    <button
                      type="button"
                      onClick={handleSendFollowUp}
                      disabled={!replyInput.trim() || sending || !selectedConv?.video_id}
                      aria-label="Send message"
                      className="w-9 h-9 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-[#E2E8F0] dark:disabled:bg-slate-800 disabled:text-[#94A3B8] dark:disabled:text-slate-500 text-white flex items-center justify-center transition shrink-0 cursor-pointer"
                    >
                      {sending ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <Send className="w-4 h-4" />
                      )}
                    </button>
                  </div>
                </div>
              </>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center text-[#64748B] dark:text-slate-500 p-8 text-center">
                <MessageSquare className="w-8 h-8 mb-2 opacity-50" />
                <p className="text-xs font-medium">
                  Select a conversation from the sidebar to view messages.
                </p>
              </div>
            )}
          </section>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {convToDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Delete Conversation"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 dark:bg-black/70 backdrop-blur-sm p-4"
        >
          <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-700/80 rounded-2xl max-w-md w-full p-6 shadow-xl space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-red-50 dark:bg-red-500/15 border border-red-200 dark:border-red-500/30 flex items-center justify-center text-red-600 dark:text-red-400 shrink-0">
                <Trash2 className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <h3 className="text-base font-semibold text-[#172033] dark:text-white">
                  Delete Conversation
                </h3>
                <p className="text-sm text-[#475569] dark:text-slate-300 mt-1">
                  Are you sure you want to delete this conversation?
                </p>
                <p className="text-xs text-[#64748B] dark:text-slate-400 mt-1 truncate">
                  {getDisplayTitle(convToDelete, customTitles)}
                </p>
              </div>
            </div>
            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setConvToDelete(null)}
                disabled={Boolean(deletingId)}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-[#475569] dark:text-slate-300 hover:text-[#172033] dark:hover:text-white bg-[#F8FAFC] dark:bg-slate-800 hover:bg-[#F1F5F9] dark:hover:bg-slate-700 border border-[#CBD5E1] dark:border-slate-700 transition cursor-pointer disabled:opacity-50"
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
                    <span>Deleting…</span>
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
