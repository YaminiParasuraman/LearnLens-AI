import { useCallback, useEffect, useRef, useState } from 'react';
import {
  fetchConversationDetail,
  fetchConversations,
  deleteConversation as deleteConversationRequest,
  sendChatMessage,
  subscribeToDataChanges,
} from '../../services/api';

const CONTEXT_CHANGED_EVENT = 'learnlens:assistant-context-changed';

function sortConversations(conversations) {
  return [...conversations].sort((a, b) => b.id - a.id);
}

function normalizeStoredMessages(messages, videoId) {
  return [...messages]
    .sort((a, b) => a.id - b.id)
    .map((message) => ({
      id: message.id,
      sender: message.sender,
      text: message.text,
      foundInLecture: true,
      videoId,
      evidence_timestamp: message.evidence_timestamp || null,
      evidence_text: message.evidence_text || null,
      sources: [],
      visualEvidence: null,
    }));
}

function normalizeAssistantResponse(response, videoId) {
  const foundInLecture = response?.found_in_lecture !== false;
  const sources = response?.sources || [];
  const visual = response?.visual_evidence;

  return {
    id: response?.message_id || `ai-${Date.now()}`,
    sender: 'assistant',
    text: response?.answer || response?.message || 'No response received.',
    foundInLecture,
    videoId,
    videoTitle: response?.video_title,
    teacherExplanation: foundInLecture ? response?.explanation || null : null,
    evidence_timestamp: response?.timestamp || response?.evidence_timestamp || null,
    evidence_text: response?.evidence || response?.evidence_text || null,
    start_time: response?.start_time ?? sources[0]?.start_time,
    end_time: response?.end_time ?? sources[0]?.end_time,
    visualEvidence: visual
      ? {
          frameId: visual.frame_id,
          videoId: visual.video_id || videoId,
          imageUrl: visual.image_url,
          timestamp: visual.timestamp_formatted,
          startTime: visual.timestamp,
          description: visual.visual_description,
          ocrText: visual.ocr_text,
          relevanceScore: visual.relevance_score,
        }
      : null,
    sources,
  };
}

export function getMessageEvidence(message, fallbackVideoId) {
  if (!message) return null;
  const source = message.sources?.[0];
  const visualEvidence = message.visualEvidence || null;
  const timeRange =
    message.evidence_timestamp ||
    source?.timestamp ||
    visualEvidence?.timestamp ||
    '';
  const summary =
    message.evidence_text ||
    source?.text ||
    visualEvidence?.description ||
    '';

  if (!timeRange && !summary && !visualEvidence && !message.sources?.length) {
    return null;
  }

  return {
    segmentId: source?.chunk_id || '1',
    videoId: source?.video_id || message.videoId || fallbackVideoId,
    timeRange,
    startTime:
      message.start_time ??
      source?.start_time ??
      visualEvidence?.startTime,
    summary,
    visualEvidence,
  };
}

export default function useAssistantChat({ videoId, onMessageSent } = {}) {
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isHistoryRefreshing, setIsHistoryRefreshing] = useState(false);
  const [historyVideoId, setHistoryVideoId] = useState(null);
  const [error, setError] = useState(null);
  const instanceId = useRef({});
  const currentVideoId = useRef(videoId);
  currentVideoId.current = videoId;
  const isHistoryLoading =
    isHistoryRefreshing ||
    (Boolean(videoId) && Number(historyVideoId) !== Number(videoId));

  const broadcastContext = useCallback((conversationId, contextVideoId = videoId) => {
    if (!contextVideoId) return;
    window.dispatchEvent(new CustomEvent(CONTEXT_CHANGED_EVENT, {
      detail: {
        source: instanceId.current,
        videoId: Number(contextVideoId),
        conversationId,
      },
    }));
  }, [videoId]);

  const loadConversation = useCallback(async (conversationId, expectedVideoId = videoId) => {
    const data = await fetchConversationDetail(conversationId);
    if (Number(currentVideoId.current) !== Number(expectedVideoId)) return;
    setActiveConversationId(Number(conversationId));
    setMessages(normalizeStoredMessages(data?.messages || [], expectedVideoId));
    setError(null);
  }, [videoId]);

  useEffect(() => {
    let cancelled = false;

    if (!videoId) {
      setConversations([]);
      setActiveConversationId(null);
      setMessages([]);
      setHistoryVideoId(null);
      setError(null);
      return undefined;
    }

    setConversations([]);
    setActiveConversationId(null);
    setMessages([]);
    setIsHistoryRefreshing(true);
    setError(null);

    async function restoreLatestConversation() {
      try {
        const list = await fetchConversations(Number(videoId));
        if (cancelled) return;
        const sorted = sortConversations(Array.isArray(list) ? list : []);
        setConversations(sorted);
        if (sorted.length > 0) {
          const detail = await fetchConversationDetail(sorted[0].id);
          if (cancelled) return;
          setActiveConversationId(sorted[0].id);
          setMessages(normalizeStoredMessages(detail?.messages || [], videoId));
        }
      } catch (loadError) {
        if (!cancelled) {
          setError(loadError.message || 'Failed to load conversation history.');
        }
      } finally {
        if (!cancelled) {
          setHistoryVideoId(Number(videoId));
          setIsHistoryRefreshing(false);
        }
      }
    }

    restoreLatestConversation();
    return () => {
      cancelled = true;
    };
  }, [videoId]);

  useEffect(() => {
    const handleContextChanged = async (event) => {
      const context = event.detail;
      if (
        !context ||
        context.source === instanceId.current ||
        Number(context.videoId) !== Number(currentVideoId.current)
      ) {
        return;
      }

      if (!context.conversationId) {
        setActiveConversationId(null);
        setMessages([]);
        setError(null);
        return;
      }

      setIsHistoryRefreshing(true);
      try {
        const [detail, list] = await Promise.all([
          fetchConversationDetail(context.conversationId),
          fetchConversations(context.videoId),
        ]);
        if (Number(currentVideoId.current) !== Number(context.videoId)) return;
        setConversations(sortConversations(Array.isArray(list) ? list : []));
        setActiveConversationId(Number(context.conversationId));
        setMessages(normalizeStoredMessages(detail?.messages || [], context.videoId));
        setError(null);
      } catch (syncError) {
        setError(syncError.message || 'Failed to sync conversation.');
      } finally {
        if (Number(currentVideoId.current) === Number(context.videoId)) {
          setIsHistoryRefreshing(false);
        }
      }
    };

    window.addEventListener(CONTEXT_CHANGED_EVENT, handleContextChanged);
    return () => window.removeEventListener(CONTEXT_CHANGED_EVENT, handleContextChanged);
  }, []);

  useEffect(() => {
    if (!videoId || isLoading) return undefined;
    let cancelled = false;
    const refreshConversations = async () => {
      try {
        const list = await fetchConversations(Number(videoId));
        if (cancelled || Number(currentVideoId.current) !== Number(videoId)) return;
        const sorted = sortConversations(Array.isArray(list) ? list : []);
        setConversations(sorted);
        if (
          activeConversationId &&
          !sorted.some((conversation) => Number(conversation.id) === Number(activeConversationId))
        ) {
          setActiveConversationId(null);
          setMessages([]);
          setError(null);
          broadcastContext(null, videoId);
        }
      } catch (refreshError) {
        if (!cancelled) {
          setError(refreshError.message || 'Failed to refresh conversation history.');
        }
      }
    };

    const unsubscribe = subscribeToDataChanges('conversations', refreshConversations);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [activeConversationId, broadcastContext, isLoading, videoId]);

  const startNewChat = useCallback(() => {
    setActiveConversationId(null);
    setMessages([]);
    setError(null);
    broadcastContext(null);
  }, [broadcastContext]);

  const selectConversation = useCallback(async (conversationId) => {
    if (!conversationId || isHistoryLoading) return;
    setIsHistoryRefreshing(true);
    try {
      await loadConversation(conversationId);
      broadcastContext(conversationId);
    } catch (loadError) {
      setError(loadError.message || 'Failed to load conversation.');
    } finally {
      setIsHistoryRefreshing(false);
    }
  }, [broadcastContext, isHistoryLoading, loadConversation]);

  const removeConversation = useCallback(async (conversationId) => {
    try {
      await deleteConversationRequest(conversationId);
      setConversations((previous) =>
        previous.filter((conversation) => Number(conversation.id) !== Number(conversationId))
      );
      if (Number(activeConversationId) === Number(conversationId)) {
        setActiveConversationId(null);
        setMessages([]);
        setError(null);
        broadcastContext(null);
      }
    } catch (deleteError) {
      setError(deleteError.message || 'Failed to delete conversation.');
      throw deleteError;
    }
  }, [activeConversationId, broadcastContext]);

  const sendMessage = useCallback(async (question) => {
    const questionText = (question || '').trim();
    if (!questionText || isLoading || isHistoryLoading) return;
    if (!videoId) {
      setError('Please upload or select a lecture first.');
      return;
    }

    setError(null);
    setMessages((previous) => [
      ...previous,
      {
        id: `temp-${Date.now()}`,
        sender: 'user',
        text: questionText,
        videoId,
      },
    ]);
    setIsLoading(true);

    try {
      const response = await sendChatMessage({
        video_id: Number(videoId),
        question: questionText,
        top_k: 5,
        conversation_id: activeConversationId,
      });
      const conversationId = response?.conversation_id || activeConversationId;
      if (conversationId) {
        setActiveConversationId(Number(conversationId));
        broadcastContext(Number(conversationId));
        try {
          const list = await fetchConversations(Number(videoId));
          setConversations(sortConversations(Array.isArray(list) ? list : []));
        } catch (refreshError) {
          setError(refreshError.message || 'Message sent, but conversation history could not be refreshed.');
        }
      }
      setMessages((previous) => [
        ...previous,
        normalizeAssistantResponse(response, videoId),
      ]);
      if (onMessageSent) onMessageSent();
    } catch (sendError) {
      setError(sendError.message || 'Failed to get AI response.');
    } finally {
      setIsLoading(false);
    }
  }, [activeConversationId, broadcastContext, isHistoryLoading, isLoading, onMessageSent, videoId]);

  return {
    conversations,
    activeConversationId,
    messages,
    isLoading,
    isHistoryLoading,
    error,
    startNewChat,
    selectConversation,
    removeConversation,
    sendMessage,
  };
}
