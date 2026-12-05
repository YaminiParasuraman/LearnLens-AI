import React, { useState, useEffect, useRef } from 'react';
import {
  MessageSquare,
  RotateCw,
  Send,
  Loader2,
  AlertCircle,
} from 'lucide-react';
import AssistantMessage from './AssistantMessage';
import useAssistantChat from './useAssistantChat';

const DEFAULT_WELCOME_MESSAGE = {
  id: 'welcome',
  sender: 'assistant',
  text: 'Hello! I am your RAG Learning Assistant. Ask me any question about this lecture, and I will find the exact evidence from the transcript.',
  foundInLecture: true
};

export default function AIAssistant({ videoId = null, onSeekTimestamp, onMessageSent, externalQuestion = null }) {
  const [inputPrompt, setInputPrompt] = useState('');
  const {
    messages,
    isLoading,
    isHistoryLoading,
    error,
    startNewChat,
    sendMessage,
  } = useAssistantChat({ videoId, onMessageSent });
  const displayMessages = messages.length > 0 ? messages : [DEFAULT_WELCOME_MESSAGE];
  const messageEndRef = useRef(null);
  const scrollContainerRef = useRef(null);
  const isNearBottomRef = useRef(true);
  const textareaRef = useRef(null);

  const handleMessagesScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    isNearBottomRef.current = distanceFromBottom < 80;
  };

  // Auto-scroll only if user is near the bottom
  const scrollToBottom = (force = false) => {
    if (force || isNearBottomRef.current) {
      messageEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isLoading]);

  // Auto-resize textarea based on content
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 128)}px`;
  }, [inputPrompt]);

  // Handle questions submitted from TopNav search bar
  useEffect(() => {
    if (externalQuestion?.text && !isLoading) {
      setInputPrompt(externalQuestion.text);
      setTimeout(() => {
        textareaRef.current?.focus();
      }, 50);
    }
  }, [externalQuestion]);

  const handleResetChat = () => {
    startNewChat();
  };

  const handleSendMessage = async (e) => {
    if (e) {
      if (typeof e.preventDefault === 'function') e.preventDefault();
      if (typeof e.stopPropagation === 'function') e.stopPropagation();
    }
    const queryText = inputPrompt.trim();
    if (!queryText || isLoading || isHistoryLoading || !videoId) return;
    setInputPrompt('');

    // Re-focus the textarea after submitting
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 0);

    isNearBottomRef.current = true;
    await sendMessage(queryText);
    setTimeout(() => textareaRef.current?.focus(), 50);
  };

  const handleKeyDown = (e) => {
    // If Enter is pressed without Shift: submit the question
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      e.stopPropagation();
      handleSendMessage(e);
    }
    // If Shift + Enter is pressed: standard textarea behavior (inserts new line)
  };

  return (
    <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800/80 rounded-2xl p-4 shadow-sm dark:shadow-lg flex flex-col justify-between h-full">
      {/* Top Header */}
      <div className="flex flex-col flex-1 min-h-0">
        <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0] dark:border-slate-800/80 bg-white dark:bg-transparent">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-[#EEF2FF] dark:bg-indigo-600/30 border border-[#C7D2FE] dark:border-indigo-500/30 flex items-center justify-center text-[#2563EB] dark:text-indigo-400">
              <MessageSquare className="w-4 h-4 fill-current" />
            </div>
            <h2 className="font-semibold text-[#172033] dark:text-white text-sm tracking-wide">
              AI Learning Assistant
            </h2>
            {/* RAG Powered Badge */}
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[#ECFDF5] dark:bg-emerald-950/80 text-[#047857] dark:text-emerald-400 border border-[#A7F3D0] dark:border-emerald-800/60 shadow-sm">
              <span className="w-1.5 h-1.5 rounded-full bg-[#059669] dark:bg-emerald-400 animate-pulse" />
              RAG Powered
            </span>
          </div>

          <button
            type="button"
            onClick={handleResetChat}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-[#334155] dark:text-slate-300 hover:text-[#172033] dark:hover:text-white bg-[#F8FAFC] dark:bg-slate-800/70 hover:bg-[#F1F5F9] dark:hover:bg-slate-800 border border-[#CBD5E1] dark:border-slate-700/60 transition cursor-pointer"
          >
            <RotateCw className="w-3.5 h-3.5 text-[#64748B] dark:text-slate-400" />
            <span>New Chat</span>
          </button>
        </div>

        {/* Message Thread */}
        <div
          ref={scrollContainerRef}
          onScroll={handleMessagesScroll}
          className="mt-4 space-y-4 flex-1 min-h-0 max-h-[520px] overflow-y-auto pr-1 scrollbar-thin scrollbar-thumb-slate-300 dark:scrollbar-thumb-slate-800"
        >
          {/* History loading spinner */}
          {isHistoryLoading && (
            <div className="flex items-center justify-center py-6 text-xs text-[#2563EB] dark:text-indigo-400 gap-2">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Restoring previous lecture conversation...</span>
            </div>
          )}

          {displayMessages.map((msg) => {
            if (msg.sender === 'user') {
              return (
                <div key={msg.id} className="flex justify-end">
                  <div className="bg-[#EEF2FF] dark:bg-[#4338ca] text-[#3730A3] dark:text-white border border-[#C7D2FE] dark:border-transparent text-xs sm:text-sm font-medium py-2.5 px-4 rounded-2xl rounded-tr-sm shadow-sm dark:shadow-md max-w-sm sm:max-w-md">
                    {msg.text}
                  </div>
                </div>
              );
            }

            return (
              <AssistantMessage
                key={msg.id}
                message={msg}
                videoId={videoId}
                onSeek={onSeekTimestamp}
              />
            );
          })}

          {/* Suggested Questions when starting a fresh/empty chat */}
          {!isHistoryLoading && messages.length <= 1 && (
            <div className="pl-8 flex flex-wrap gap-2">
              {[
                'Summarize the main concepts',
                'What examples were discussed?',
                'Explain the key definitions'
              ].map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => {
                    setInputPrompt(suggestion);
                    textareaRef.current?.focus();
                  }}
                  className="text-[11px] px-3 py-1.5 rounded-xl bg-[#F8FAFC] dark:bg-[#151c30] hover:bg-[#EEF2FF] dark:hover:bg-[#1b243d] text-[#475569] dark:text-slate-300 hover:text-[#3730A3] dark:hover:text-white border border-[#E2E8F0] dark:border-slate-800 hover:border-[#C7D2FE] dark:hover:border-indigo-500/40 transition cursor-pointer text-left"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          )}

          {/* Loading indicator */}
          {isLoading && (
            <div className="flex items-center gap-2.5 pl-2 text-xs text-[#64748B] dark:text-slate-400">
              <Loader2 className="w-4 h-4 text-[#2563EB] dark:text-indigo-400 animate-spin" />
              <span>Searching lecture transcript and generating grounded explanation...</span>
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 rounded-xl bg-[#FEF2F2] dark:bg-red-500/10 border border-[#FECACA] dark:border-red-500/30 p-2.5 text-xs text-[#B91C1C] dark:text-red-300">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Dummy element for smooth auto-scroll to bottom */}
          <div ref={messageEndRef} />
        </div>
      </div>

      {/* Input box */}
      <form onSubmit={handleSendMessage} className="mt-4 pt-3 border-t border-[#E2E8F0] dark:border-slate-800/80 flex gap-2 items-end">
        <textarea
          ref={textareaRef}
          rows={1}
          value={inputPrompt}
          onChange={(e) => setInputPrompt(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!videoId || isLoading || isHistoryLoading}
          placeholder="Ask a question about this lecture... (Press Enter to send, Shift+Enter for new line)"
          className="flex-1 bg-white dark:bg-[#0b0f19] border border-[#CBD5E1] dark:border-slate-800 rounded-xl px-3.5 py-2 text-xs text-[#172033] dark:text-slate-200 placeholder-[#64748B] dark:placeholder-slate-500 focus:outline-none focus:border-[#2563EB] dark:focus:border-indigo-500 focus:bg-white dark:focus:bg-[#0b0f19] transition disabled:opacity-50 resize-none max-h-32 min-h-[38px] leading-relaxed"
        />
        <button
          type="submit"
          disabled={!videoId || isLoading || isHistoryLoading || !inputPrompt.trim()}
          className="px-3.5 py-2.5 bg-[#2563EB] dark:bg-indigo-600 hover:bg-blue-700 dark:hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs flex items-center justify-center transition shadow-sm dark:shadow-md dark:shadow-indigo-600/30 shrink-0 mb-0.5 cursor-pointer"
          title="Send message"
        >
          {isLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
        </button>
      </form>
    </div>
  );
}
