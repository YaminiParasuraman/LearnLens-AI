import React, { useState, useEffect, useRef } from 'react';
import {
  MessageSquare,
  Sparkles,
  RotateCw,
  BookOpen,
  Send,
  Loader2,
  AlertCircle,
  FileText
} from 'lucide-react';
import EvidenceCard from './EvidenceCard';
import { sendChatMessage, fetchConversations } from '../../services/api';

const DEFAULT_WELCOME_MESSAGE = {
  id: 'welcome',
  sender: 'assistant',
  text: 'Hello! I am your RAG Learning Assistant. Ask me any question about this lecture, and I will find the exact evidence from the transcript.',
  foundInLecture: true
};

export default function AIAssistant({ videoId = null, onSeekTimestamp, onMessageSent, externalQuestion = null }) {
  const [messages, setMessages] = useState([DEFAULT_WELCOME_MESSAGE]);
  const [inputPrompt, setInputPrompt] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);
  const [conversationId, setConversationId] = useState(null);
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

  // Load previous conversation history for this video on mount or when videoId changes
  useEffect(() => {
    if (!videoId) {
      setConversationId(null);
      setMessages([DEFAULT_WELCOME_MESSAGE]);
      setIsHistoryLoading(false);
      return;
    }

    let isCancelled = false;

    async function loadHistory() {
      setIsHistoryLoading(true);
      try {
        const convs = await fetchConversations(Number(videoId));
        if (isCancelled) return;

        if (convs && convs.length > 0) {
          // Sort conversations descending by id to get the latest active session
          const sortedConvs = [...convs].sort((a, b) => b.id - a.id);
          const activeConv = sortedConvs[0];

          if (activeConv && activeConv.messages && activeConv.messages.length > 0) {
            setConversationId(activeConv.id);

            // Reconstruct messages array from persistent database records in chronological order
            const sortedMsgs = [...activeConv.messages].sort((a, b) => a.id - b.id);
            const loaded = sortedMsgs.map((m) => {
              if (m.sender === 'user') {
                return {
                  id: m.id,
                  sender: 'user',
                  text: m.text
                };
              }

              // Assistant message
              return {
                id: m.id,
                sender: 'assistant',
                text: m.text,
                foundInLecture: true,
                evidence: m.evidence_timestamp ? {
                  segmentId: '1',
                  timeRange: m.evidence_timestamp,
                  startTime: 0,
                  summary: m.evidence_text || ''
                } : null
              };
            });

            setMessages([DEFAULT_WELCOME_MESSAGE, ...loaded]);
            return;
          }
        }

        // If no conversations found, reset to initial welcome message
        setConversationId(null);
        setMessages([DEFAULT_WELCOME_MESSAGE]);
      } catch (err) {
        console.error('Failed to load chat history:', err);
        // Do not erase existing messages on network glitch
      } finally {
        if (!isCancelled) {
          setIsHistoryLoading(false);
        }
      }
    }

    loadHistory();

    return () => {
      isCancelled = true;
    };
  }, [videoId]);

  const handleResetChat = () => {
    setConversationId(null);
    setMessages([
      {
        id: Date.now(),
        sender: 'assistant',
        text: 'New chat session started. Ask me anything about this lecture!',
        foundInLecture: true
      }
    ]);
  };

  const handleSendMessage = async (e) => {
    if (e) {
      if (typeof e.preventDefault === 'function') e.preventDefault();
      if (typeof e.stopPropagation === 'function') e.stopPropagation();
    }
    if (!inputPrompt.trim() || isLoading) return;

    const queryText = inputPrompt.trim();
    setInputPrompt('');

    // Re-focus the textarea after submitting
    setTimeout(() => {
      textareaRef.current?.focus();
    }, 0);

    const userMsg = {
      id: Date.now(),
      sender: 'user',
      text: queryText
    };

    setMessages((prev) => [...prev, userMsg]);
    isNearBottomRef.current = true;
    setIsLoading(true);

    try {
      const response = await sendChatMessage({
        video_id: videoId || 1,
        question: queryText,
        top_k: 5,
        conversation_id: conversationId
      });

      if (response.conversation_id) {
        setConversationId(response.conversation_id);
      }

      const isFound = response.found_in_lecture !== false;

      const aiMsg = {
        id: Date.now() + 1,
        sender: 'assistant',
        text: response.answer,
        foundInLecture: isFound,
        videoTitle: response.video_title,
        teacherExplanation: isFound ? response.explanation : null,
        evidence: isFound && (response.evidence || response.visual_evidence) ? {
          segmentId: response.sources?.[0]?.chunk_id || '1',
          timeRange: response.timestamp || '00:00',
          startTime: response.visual_evidence?.timestamp !== undefined
            ? response.visual_evidence.timestamp
            : (response.sources?.[0]?.start_time !== undefined ? response.sources[0].start_time : 0),
          summary: response.evidence,
          slideTitle: response.video_title || 'Lecture Slide',
          visualEvidence: response.visual_evidence ? {
            frameId: response.visual_evidence.frame_id,
            imageUrl: response.visual_evidence.image_url,
            timestamp: response.visual_evidence.timestamp_formatted,
            startTime: response.visual_evidence.timestamp,
            description: response.visual_evidence.visual_description,
            ocrText: response.visual_evidence.ocr_text,
            relevanceScore: response.visual_evidence.relevance_score
          } : null
        } : null,
        sources: response.sources || []
      };

      setMessages((prev) => [...prev, aiMsg]);
      if (onMessageSent) {
        onMessageSent();
      }
    } catch (err) {
      const errorMsg = {
        id: Date.now() + 1,
        sender: 'assistant',
        text: `Error connecting to RAG service: ${err.message || 'Please check your connection and try again.'}`,
        isError: true,
        foundInLecture: false
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setIsLoading(false);
      setTimeout(() => {
        textareaRef.current?.focus();
      }, 50);
    }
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
    <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-4 shadow-lg flex flex-col justify-between h-full">
      {/* Top Header */}
      <div className="flex flex-col flex-1 min-h-0">
        <div className="flex items-center justify-between pb-3 border-b border-slate-800/80">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-indigo-600/30 border border-indigo-500/30 flex items-center justify-center text-indigo-400">
              <MessageSquare className="w-4 h-4 fill-current" />
            </div>
            <h2 className="font-semibold text-white text-sm tracking-wide">
              AI Learning Assistant
            </h2>
            {/* RAG Powered Badge */}
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-950/80 text-emerald-400 border border-emerald-800/60 shadow-sm">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              RAG Powered
            </span>
          </div>

          <button
            type="button"
            onClick={handleResetChat}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-slate-300 hover:text-white bg-slate-800/70 hover:bg-slate-800 border border-slate-700/60 transition"
          >
            <RotateCw className="w-3.5 h-3.5" />
            <span>New Chat</span>
          </button>
        </div>

        {/* Message Thread */}
        <div
          ref={scrollContainerRef}
          onScroll={handleMessagesScroll}
          className="mt-4 space-y-4 flex-1 min-h-0 max-h-[520px] overflow-y-auto pr-1 scrollbar-thin scrollbar-thumb-slate-800"
        >
          {/* History loading spinner */}
          {isHistoryLoading && (
            <div className="flex items-center justify-center py-6 text-xs text-indigo-400 gap-2">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Restoring previous lecture conversation...</span>
            </div>
          )}

          {messages.map((msg) => {
            if (msg.sender === 'user') {
              return (
                <div key={msg.id} className="flex justify-end">
                  <div className="bg-[#4338ca] text-white text-xs sm:text-sm font-medium py-2.5 px-4 rounded-2xl rounded-tr-sm shadow-md max-w-sm sm:max-w-md">
                    {msg.text}
                  </div>
                </div>
              );
            }

            return (
              <div key={msg.id} className="space-y-3">
                {/* AI Text bubble with star or alert icon */}
                <div className="flex items-start gap-2.5">
                  <div className={`w-6 h-6 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                    msg.isError
                      ? 'bg-red-500/20 text-red-400'
                      : !msg.foundInLecture
                      ? 'bg-amber-500/20 text-amber-400'
                      : 'bg-blue-500/20 text-blue-400'
                  }`}>
                    {msg.isError ? (
                      <AlertCircle className="w-3.5 h-3.5" />
                    ) : !msg.foundInLecture ? (
                      <AlertCircle className="w-3.5 h-3.5" />
                    ) : (
                      <Sparkles className="w-3.5 h-3.5" />
                    )}
                  </div>
                  <div className="flex-1">
                    <p className={`text-xs sm:text-sm leading-relaxed ${
                      msg.isError
                        ? 'text-red-300'
                        : !msg.foundInLecture
                        ? 'text-amber-200'
                        : 'text-slate-200'
                    }`}>
                      {msg.text}
                    </p>
                  </div>
                </div>

                {/* Evidence From Lecture Card */}
                {msg.evidence && (
                  <div className="pl-8">
                    <EvidenceCard
                      evidence={msg.evidence}
                      onSeek={onSeekTimestamp}
                    />
                  </div>
                )}

                {/* Teacher's Explanation */}
                {msg.teacherExplanation && (
                  <div className="pl-8">
                    <div className="bg-[#151c30] border border-slate-800/90 rounded-xl p-3 space-y-1.5">
                      <div className="flex items-center gap-2 text-indigo-400 font-semibold text-xs">
                        <BookOpen className="w-3.5 h-3.5" />
                        <span>Teacher's Explanation</span>
                      </div>
                      <p className="text-xs text-slate-300 leading-relaxed">
                        {msg.teacherExplanation}
                      </p>
                    </div>
                  </div>
                )}

                {/* Retrieved Sources Reference Pills */}
                {msg.sources && msg.sources.length > 0 && (
                  <div className="pl-8 flex flex-wrap gap-1.5 items-center">
                    <span className="text-[10px] text-slate-500 flex items-center gap-1">
                      <FileText className="w-2.5 h-2.5" /> Sources:
                    </span>
                    {msg.sources.map((s, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => onSeekTimestamp && onSeekTimestamp(s.start_time)}
                        className="text-[10px] px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700/60 transition font-mono"
                        title={`Jump to ${s.timestamp}`}
                        aria-label={`Jump to ${s.timestamp}`}
                      >
                        [{s.timestamp}]
                      </button>
                    ))}
                  </div>
                )}
              </div>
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
                  className="text-[11px] px-3 py-1.5 rounded-xl bg-[#151c30] hover:bg-[#1b243d] text-slate-300 hover:text-white border border-slate-800 hover:border-indigo-500/40 transition cursor-pointer text-left"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          )}

          {/* Loading indicator */}
          {isLoading && (
            <div className="flex items-center gap-2.5 pl-2 text-xs text-slate-400">
              <Loader2 className="w-4 h-4 text-indigo-400 animate-spin" />
              <span>Searching lecture transcript and generating grounded explanation...</span>
            </div>
          )}

          {/* Dummy element for smooth auto-scroll to bottom */}
          <div ref={messageEndRef} />
        </div>
      </div>

      {/* Input box */}
      <form onSubmit={handleSendMessage} className="mt-4 pt-3 border-t border-slate-800/80 flex gap-2 items-end">
        <textarea
          ref={textareaRef}
          rows={1}
          value={inputPrompt}
          onChange={(e) => setInputPrompt(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={isLoading}
          placeholder="Ask a question about this lecture... (Press Enter to send, Shift+Enter for new line)"
          className="flex-1 bg-[#0b0f19] border border-slate-800 rounded-xl px-3.5 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 transition disabled:opacity-50 resize-none max-h-32 min-h-[38px] leading-relaxed"
        />
        <button
          type="submit"
          disabled={isLoading || !inputPrompt.trim()}
          className="px-3.5 py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs flex items-center justify-center transition shadow-md shadow-indigo-600/30 shrink-0 mb-0.5"
          title="Send message"
        >
          {isLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
        </button>
      </form>
    </div>
  );
}
