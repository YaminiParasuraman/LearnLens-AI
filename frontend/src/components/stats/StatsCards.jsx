import React, { useEffect, useState } from 'react';
import { Play, MessageSquare, BookOpen, Trophy } from 'lucide-react';
import { fetchVideos, fetchNotes, fetchConversations, fetchQuizzes } from '../../services/api';

const cardConfig = [
  {
    id: 'videos',
    label: 'My Videos',
    icon: Play,
    bgColor: 'bg-blue-600',
    cardBg: 'bg-[#121c33]/90',
    borderColor: 'border-blue-500/20'
  },
  {
    id: 'conversations',
    label: 'Conversations',
    icon: MessageSquare,
    bgColor: 'bg-emerald-600',
    cardBg: 'bg-[#0f2425]/90',
    borderColor: 'border-emerald-500/20'
  },
  {
    id: 'notes',
    label: 'Notes',
    icon: BookOpen,
    bgColor: 'bg-purple-600',
    cardBg: 'bg-[#1d1633]/90',
    borderColor: 'border-purple-500/20'
  },
  {
    id: 'quizzes',
    label: 'Quizzes',
    icon: Trophy,
    bgColor: 'bg-amber-600',
    cardBg: 'bg-[#291c13]/90',
    borderColor: 'border-amber-500/20'
  }
];

export default function StatsCards({ refreshTrigger = 0, onNavigate }) {
  const [counts, setCounts] = useState({
    videos: 0,
    conversations: 0,
    notes: 0,
    quizzes: 0
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadCounts() {
      try {
        const [videos, conversations, notes, quizzes] = await Promise.all([
          fetchVideos().catch(() => []),
          fetchConversations().catch(() => []),
          fetchNotes().catch(() => []),
          fetchQuizzes().catch(() => [])
        ]);
        setCounts({
          videos: videos.length,
          conversations: conversations.length,
          notes: notes.length,
          quizzes: quizzes.length
        });
      } catch (err) {
        console.error('Failed to load stats:', err);
      } finally {
        setLoading(false);
      }
    }
    loadCounts();
  }, [refreshTrigger]);

  const handleCardClick = (cardId) => {
    if (cardId === 'videos') {
      if (counts.videos === 0 && onNavigate) {
        onNavigate('upload');
      } else {
        document.getElementById('video-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
      return;
    }
    if (!onNavigate) return;
    if (cardId === 'conversations') onNavigate('history');
    else if (cardId === 'notes') onNavigate('notes');
    else if (cardId === 'quizzes') onNavigate('quiz');
  };

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4">
      {cardConfig.map((card) => {
        const Icon = card.icon;
        const value = counts[card.id] ?? 0;
        return (
          <div
            key={card.id}
            onClick={() => handleCardClick(card.id)}
            className={`${card.cardBg} border ${card.borderColor} rounded-2xl p-4 flex items-center gap-4 shadow-sm hover:border-slate-700 transition duration-150 cursor-pointer group`}
          >
            <div className={`w-11 h-11 rounded-xl ${card.bgColor} flex items-center justify-center text-white shrink-0 shadow-md group-hover:scale-105 transition-transform`}>
              <Icon className="w-5 h-5 fill-current" />
            </div>
            <div>
              <p className="text-xs text-slate-400 font-medium group-hover:text-slate-300 transition">{card.label}</p>
              <h3 className="text-2xl font-bold text-white tracking-tight">
                {loading ? '...' : value}
              </h3>
            </div>
          </div>
        );
      })}
    </div>
  );
}
