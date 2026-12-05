import React, { useState, useEffect, useRef } from 'react';
import {
  Sparkles,
  ArrowLeft,
  Plus,
  History,
  Send,
  Loader2,
  MessageSquare,
  X,
  AlertCircle,
  Trash2,
} from 'lucide-react';
import { fetchVideos, subscribeToDataChanges } from '../services/api';
import AssistantMessage from '../components/assistant/AssistantMessage';
import useAssistantChat from '../components/assistant/useAssistantChat';

const SUGGESTED_QUESTIONS = [
  'Explain this concept simply.',
  'Summarize this lecture.',
  'Give me important points.',
  'Generate questions from this video.',
];

export default function AIAssistantPage({
  initialVideoId = null,
  onVideoSelect,
  initialQuestion = null,
  onBack,
  onSeekVideo,
}) {
  const [videos, setVideos] = useState([]);
  const [selectedVideoId, setSelectedVideoId] = useState(initialVideoId);
  const [input, setInput] = useState('');
  const [showMobileHistory, setShowMobileHistory] = useState(false);
  const [conversationToDelete, setConversationToDelete] = useState(null);
  const [deletingConversationId, setDeletingConversationId] = useState(null);
  const [deleteError, setDeleteError] = useState('');

  const {
    conversations,
    activeConversationId,
    messages,
    isLoading: sending,
    isHistoryLoading: loadingHistory,
    error,
    startNewChat,
    selectConversation,
    removeConversation,
    sendMessage,
  } = useAssistantChat({ videoId: selectedVideoId });
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);
  const handledInitialQuestionId = useRef(null);

  useEffect(() => {
    if (initialVideoId && Number(initialVideoId) !== Number(selectedVideoId)) {
      setSelectedVideoId(Number(initialVideoId));
    }
  }, [initialVideoId, selectedVideoId]);

  // Load user's videos
  useEffect(() => {
    let cancelled = false;
    const loadVideos = () => {
      fetchVideos()
        .then((list) => {
          if (cancelled) return;
          const items = Array.isArray(list) ? list : [];
          setVideos(items);
          if (!selectedVideoId && items.length > 0) {
            const completed = items.find((v) => v.status === 'Completed');
            setSelectedVideoId((completed || items[0]).id);
          }
        })
        .catch(() => {});
    };
    loadVideos();
    const unsubscribe = subscribeToDataChanges('videos', loadVideos);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [selectedVideoId]);

  // Auto-scroll to latest message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  // Handle initialQuestion from TopNav search
  useEffect(() => {
    if (
      initialQuestion?.text &&
      selectedVideoId &&
      !loadingHistory &&
      handledInitialQuestionId.current !== initialQuestion.id
    ) {
      handledInitialQuestionId.current = initialQuestion.id;
      handleSend(initialQuestion.text);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQuestion?.id, selectedVideoId, loadingHistory]);

  // Auto-resize textarea
  const handleInputChange = (e) => {
    setInput(e.target.value);
    const el = textareaRef.current;
    if (el) {
      el.style.height = 'auto';
      el.style.height = `${Math.min(el.scrollHeight, 128)}px`;
    }
  };

  const handleSelectVideo = (videoId) => {
    setSelectedVideoId(videoId);
    if (onVideoSelect) onVideoSelect(videoId);
  };

  const handleNewChat = () => {
    startNewChat();
    setShowMobileHistory(false);
  };

  const handleDeleteConversation = async () => {
    if (!conversationToDelete || deletingConversationId !== null) return;
    setDeletingConversationId(conversationToDelete.id);
    setDeleteError('');
    try {
      await removeConversation(conversationToDelete.id);
      setConversationToDelete(null);
    } catch (deleteError) {
      setDeleteError(deleteError.message || 'Failed to delete conversation.');
    } finally {
      setDeletingConversationId(null);
    }
  };

  const handleSend = async (overrideText = null) => {
    if (!overrideText) {
      setInput('');
      if (textareaRef.current) textareaRef.current.style.height = 'auto';
    }
    await sendMessage(overrideText ?? input);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const HistoryList = (
    <div className="flex flex-col h-full min-h-0">
      <div className="p-3 border-b border-slate-200 dark:border-slate-800/80 flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          Conversations
        </span>
        <button
          type="button"
          onClick={handleNewChat}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-indigo-50 dark:bg-indigo-600/20 text-indigo-700 dark:text-indigo-400 hover:bg-indigo-100 dark:hover:bg-indigo-600/30 text-xs font-medium cursor-pointer border border-indigo-200 dark:border-transparent"
        >
          <Plus className="w-3.5 h-3.5" />
          New
        </button>
      </div>
      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain p-2 space-y-1">
        {loadingHistory ? (
          <div className="p-4 text-center text-xs text-slate-500">Loading…</div>
        ) : conversations.length === 0 ? (
          <div className="p-4 text-center text-xs text-slate-500">
            No conversations yet for this lecture.
          </div>
        ) : (
          conversations.map((conv) => (
            <div
              key={conv.id}
              className={`group flex min-w-0 items-center rounded-xl transition ${
                activeConversationId === conv.id
                  ? 'bg-indigo-50 dark:bg-indigo-600/20 border border-indigo-200 dark:border-indigo-500/30'
                  : 'hover:bg-slate-100 dark:hover:bg-slate-800/60'
              }`}
            >
              <button
                type="button"
                onClick={() => {
                  selectConversation(conv.id);
                  setShowMobileHistory(false);
                }}
                className={`flex min-h-11 min-w-0 flex-1 items-center gap-2.5 px-2.5 py-2 text-left text-xs transition cursor-pointer ${
                  activeConversationId === conv.id
                    ? 'text-indigo-700 dark:text-indigo-300 font-semibold'
                    : 'text-slate-700 dark:text-slate-300'
                }`}
              >
                <MessageSquare className="w-4 h-4 shrink-0 text-slate-400" />
                <span className="truncate font-medium">
                  {conv.title || `Chat #${conv.id}`}
                </span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setDeleteError('');
                  setConversationToDelete(conv);
                }}
                aria-label={`Delete ${conv.title || `Chat #${conv.id}`}`}
                title="Delete conversation"
                className="mr-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:bg-red-100 hover:text-red-600 dark:text-slate-400 dark:hover:bg-red-500/15 dark:hover:text-red-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 touch-manipulation opacity-100 lg:opacity-0 lg:group-hover:opacity-100 lg:focus-visible:opacity-100"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-full min-h-0 bg-[#F6F8FC] dark:bg-[#0b0f19] text-[#172033] dark:text-slate-100 overflow-hidden relative">
      {/* Desktop Conversation History Sidebar */}
      <aside className="hidden lg:flex lg:w-72 flex-col bg-white dark:bg-[#0d121f] border-r border-[#E2E8F0] dark:border-slate-800/80 shrink-0">
        {HistoryList}
      </aside>

      {/* Mobile History Drawer */}
      {showMobileHistory && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-black/50 dark:bg-black/60"
            onClick={() => setShowMobileHistory(false)}
          />
          <div className="relative z-10 w-72 max-w-[80vw] bg-white dark:bg-[#0d121f] border-r border-[#E2E8F0] dark:border-slate-800 h-full min-h-0 flex flex-col">
            <div className="p-3 border-b border-[#E2E8F0] dark:border-slate-800 flex items-center justify-between">
              <span className="text-sm font-semibold text-[#172033] dark:text-white">Chat History</span>
              <button
                type="button"
                onClick={() => setShowMobileHistory(false)}
                className="p-1.5 rounded-lg text-[#64748B] hover:text-[#172033] dark:text-slate-400 dark:hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {HistoryList}
          </div>
        </div>
      )}

      {/* Main Chat Column */}
      <div className="flex-1 flex flex-col min-w-0 h-full min-h-0">
        {/* Compact Top Header */}
        <header className="shrink-0 bg-white dark:bg-[#0d121f]/95 backdrop-blur-md border-b border-[#E2E8F0] dark:border-slate-800/80 px-3 sm:px-5 py-2.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            {onBack && (
              <button
                type="button"
                onClick={onBack}
                aria-label="Back to Home"
                className="p-2 -ml-1 rounded-xl text-[#475569] hover:text-[#172033] dark:text-slate-400 dark:hover:text-white hover:bg-[#F1F5F9] dark:hover:bg-slate-800/60 transition cursor-pointer"
              >
                <ArrowLeft className="w-5 h-5" />
              </button>
            )}
            <div className="w-8 h-8 rounded-xl bg-[#EEF2FF] dark:bg-indigo-600/20 border border-[#C7D2FE] dark:border-indigo-500/30 flex items-center justify-center text-[#2563EB] dark:text-indigo-400 shrink-0">
              <Sparkles className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h1 className="text-sm sm:text-base font-bold text-[#172033] dark:text-white truncate">
                AI Assistant
              </h1>
              {videos.length > 0 && (
                <select
                  value={selectedVideoId || ''}
                  onChange={(e) => handleSelectVideo(Number(e.target.value))}
                  aria-label="Select lecture"
                  className="bg-transparent text-[11px] text-[#475569] dark:text-slate-400 focus:outline-none max-w-[170px] sm:max-w-[260px] truncate cursor-pointer"
                >
                  {videos.map((v) => (
                    <option key={v.id} value={v.id} className="bg-white dark:bg-[#0d121f] text-[#172033] dark:text-slate-200">
                      {v.title}
                    </option>
                  ))}
                </select>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => setShowMobileHistory(true)}
              aria-label="Conversation history"
              className="lg:hidden p-2 rounded-xl text-[#475569] hover:text-[#172033] dark:text-slate-400 dark:hover:text-white hover:bg-[#F1F5F9] dark:hover:bg-slate-800/60 transition cursor-pointer"
            >
              <History className="w-5 h-5" />
            </button>
            <button
              type="button"
              onClick={handleNewChat}
              aria-label="New chat"
              className="flex items-center gap-1.5 px-2.5 py-2 rounded-xl bg-[#F8FAFC] dark:bg-indigo-600/15 hover:bg-[#F1F5F9] dark:hover:bg-indigo-600/25 text-[#334155] dark:text-indigo-400 text-xs font-semibold transition cursor-pointer border border-[#CBD5E1] dark:border-transparent"
            >
              <Plus className="w-4 h-4" />
              <span className="hidden sm:inline">New Chat</span>
            </button>
          </div>
        </header>

        {/* Scrollable Chat Messages Area */}
        <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain px-3.5 sm:px-6 py-4 space-y-4">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto py-8">
              <div className="w-14 h-14 rounded-2xl bg-[#EEF2FF] dark:bg-indigo-600/15 border border-[#C7D2FE] dark:border-indigo-500/25 flex items-center justify-center text-[#2563EB] dark:text-indigo-400 mb-4">
                <Sparkles className="w-7 h-7" />
              </div>
              <h2 className="text-lg sm:text-xl font-bold text-[#172033] dark:text-white mb-2">
                What would you like to understand?
              </h2>
              <p className="text-xs sm:text-sm text-[#475569] dark:text-slate-400 mb-6 leading-relaxed">
                Ask anything about your selected lecture. Answers are grounded in the
                transcript and visual slides with timestamp citations.
              </p>
              <div className="w-full grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => handleSend(q)}
                    disabled={!selectedVideoId || sending || loadingHistory}
                    className="p-3 rounded-xl bg-white dark:bg-[#111827] hover:bg-[#F1F5F9] dark:hover:bg-slate-800/80 border border-[#E2E8F0] dark:border-slate-800 text-left text-xs font-medium text-[#172033] dark:text-slate-200 transition cursor-pointer disabled:opacity-50 min-h-[44px] shadow-sm"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="max-w-3xl mx-auto space-y-4">
              {messages.map((msg) => {
                const isUser = msg.sender === 'user';
                if (!isUser) {
                  return (
                    <div key={msg.id} className="flex justify-start">
                      <div className="w-full max-w-3xl mx-auto">
                        <AssistantMessage
                          message={msg}
                          videoId={selectedVideoId}
                          onSeek={(seconds, videoId) =>
                            onSeekVideo && onSeekVideo(videoId || selectedVideoId, seconds)
                          }
                        />
                      </div>
                    </div>
                  );
                }

                return (
                  <div key={msg.id} className="flex justify-end">
                    <div className="max-w-[88%] sm:max-w-[80%] rounded-2xl px-4 py-3 text-sm bg-[#EEF2FF] dark:bg-indigo-600 text-[#3730A3] dark:text-white border border-[#C7D2FE] dark:border-transparent rounded-br-md shadow-sm font-medium">
                      {msg.text}
                    </div>
                  </div>
                );
              })}

              {sending && (
                <div className="flex justify-start">
                  <div className="rounded-2xl rounded-bl-md px-4 py-3 bg-white dark:bg-[#111827] border border-[#E2E8F0] dark:border-slate-800 text-[#475569] dark:text-slate-400 text-xs flex items-center gap-2 shadow-sm">
                    <Loader2 className="w-4 h-4 animate-spin text-[#2563EB] dark:text-indigo-400" />
                    <span>Thinking based on lecture…</span>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* Error Banner */}
        {error && (
          <div className="mx-3.5 sm:mx-6 mb-2 px-3 py-2 rounded-xl bg-[#FEF2F2] dark:bg-rose-500/10 border border-[#FECACA] dark:border-rose-500/30 text-[#B91C1C] dark:text-rose-300 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span className="truncate">{error}</span>
          </div>
        )}

        {/* Fixed Bottom Chat Input */}
        <div className="shrink-0 bg-white dark:bg-[#0d121f]/95 backdrop-blur-md border-t border-[#E2E8F0] dark:border-slate-800/80 px-3 sm:px-6 py-2.5 pb-safe">
          <div className="max-w-3xl mx-auto flex items-end gap-2 bg-white dark:bg-[#111827] border border-[#CBD5E1] dark:border-slate-700/80 focus-within:border-[#2563EB] dark:focus-within:border-indigo-500/70 rounded-2xl px-3 py-2 transition shadow-sm dark:shadow-inner">
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={handleInputChange}
              onKeyDown={handleKeyDown}
              placeholder={
                selectedVideoId
                  ? 'Ask about this lecture…'
                  : 'Select or upload a lecture first…'
              }
              disabled={!selectedVideoId || sending || loadingHistory}
              className="flex-1 bg-transparent text-sm text-[#172033] dark:text-white placeholder-[#64748B] dark:placeholder-slate-500 resize-none focus:outline-none max-h-32 py-1.5 leading-snug"
            />
            <button
              type="button"
              onClick={() => handleSend()}
              disabled={!input.trim() || !selectedVideoId || sending || loadingHistory}
              aria-label="Send message"
              className="w-10 h-10 rounded-xl bg-[#2563EB] dark:bg-indigo-600 hover:bg-blue-700 dark:hover:bg-indigo-500 disabled:bg-[#E2E8F0] dark:disabled:bg-slate-800 disabled:text-[#94A3B8] dark:disabled:text-slate-500 text-white flex items-center justify-center transition shrink-0 cursor-pointer shadow-sm dark:shadow-md dark:shadow-indigo-600/30"
            >
              {sending ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-4 h-4" />
              )}
            </button>
          </div>
        </div>
      </div>

      {conversationToDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="assistant-delete-conversation-title"
          className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
        >
          <div className="w-full max-w-sm space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-2xl dark:border-slate-700 dark:bg-[#121827] sm:p-6">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-red-500/30 bg-red-500/10 text-red-500">
                <Trash2 className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h2 id="assistant-delete-conversation-title" className="text-sm font-semibold text-slate-900 dark:text-white">
                  Delete conversation?
                </h2>
                <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                  This will permanently delete this chat and its messages.
                </p>
                <p className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400">
                  {conversationToDelete.title || `Chat #${conversationToDelete.id}`}
                </p>
              </div>
            </div>
            {deleteError && (
              <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700 dark:bg-red-500/10 dark:text-red-300">
                {deleteError}
              </p>
            )}
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button
                type="button"
                onClick={() => setConversationToDelete(null)}
                disabled={deletingConversationId !== null}
                className="min-h-11 rounded-xl border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleDeleteConversation}
                disabled={deletingConversationId !== null}
                className="flex min-h-11 items-center justify-center gap-2 rounded-xl bg-red-600 px-4 py-2 text-xs font-semibold text-white hover:bg-red-500 disabled:opacity-60"
              >
                {deletingConversationId !== null ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Deleting…
                  </>
                ) : (
                  'Delete'
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
