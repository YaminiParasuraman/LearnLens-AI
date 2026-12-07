import React, { useCallback, useState, useEffect } from 'react';
import {
  GraduationCap,
  Upload,
  Youtube,
  FileText,
  Trophy,
  Play,
  Sparkles,
  Library,
  Film,
  ArrowRight,
  Clock
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { fetchVideos, subscribeToDataChanges } from '../services/api';
import StatsCards from '../components/stats/StatsCards';
import VideoSection from '../components/video/VideoSection';
import AIAssistant from '../components/assistant/AIAssistant';
import StudyNotesCard from '../components/notes/StudyNotesCard';
import QuizCard from '../components/quiz/QuizCard';
import QuickActionsCard from '../components/actions/QuickActionsCard';

function getYouTubeThumbnail(url) {
  if (!url) return null;
  const match = url.match(/(?:v=|\/embed\/|youtu\.be\/|\/v\/|\/shorts\/)([a-zA-Z0-9_-]{11})/);
  return match ? `https://img.youtube.com/vi/${match[1]}/mqdefault.jpg` : null;
}

const RecentVideoCard = React.memo(function RecentVideoCard({ video, onOpen }) {
  const thumb = getYouTubeThumbnail(video.source_url || video.file_path);
  const savedSec = Number(localStorage.getItem(`learnlens_progress_${video.id}`) || 0);
  const pct =
    video.duration && savedSec > 0
      ? Math.min(100, Math.round((savedSec / video.duration) * 100))
      : null;

  return (
    <button
      type="button"
      onClick={() => onOpen(video.id)}
      className="w-full flex items-center gap-3 p-3 rounded-2xl bg-white dark:bg-[#111827] hover:bg-[#F8FAFC] dark:hover:bg-[#151e30] border border-[#E2E8F0] dark:border-slate-800/80 text-left transition cursor-pointer shadow-sm dark:shadow-none"
    >
      <div className="w-20 h-14 rounded-xl bg-[#F1F5F9] dark:bg-[#090d16] overflow-hidden shrink-0 flex items-center justify-center relative">
        {thumb ? (
          <img src={thumb} alt={video.title} className="w-full h-full object-cover" />
        ) : (
          <Film className="w-5 h-5 text-[#2563EB] dark:text-indigo-400/70" />
        )}
      </div>
      <div className="min-w-0 flex-1 space-y-1">
        <p className="text-xs font-semibold text-[#172033] dark:text-white truncate">{video.title}</p>
        <div className="flex items-center gap-2 text-[11px] text-[#64748B] dark:text-slate-400">
          <span
            className={
              video.status === 'Completed'
                ? 'text-[#059669] dark:text-emerald-400 font-medium'
                : video.status === 'Failed'
                ? 'text-[#DC2626] dark:text-red-400 font-medium'
                : 'text-[#D97706] dark:text-amber-400 font-medium'
            }
          >
            {video.status}
          </span>
          {pct !== null && (
            <span className="inline-flex items-center gap-1 text-[#2563EB] dark:text-indigo-400">
              <Clock className="w-3 h-3" />
              {pct}%
            </span>
          )}
        </div>
      </div>
      <div className="w-9 h-9 rounded-xl bg-[#EEF2FF] dark:bg-indigo-600/15 text-[#2563EB] dark:text-indigo-400 flex items-center justify-center shrink-0">
        <Play className="w-4 h-4 fill-current ml-0.5" />
      </div>
    </button>
  );
});

const RecentVideosSection = React.memo(function RecentVideosSection({
  isActive,
  onNavigate,
  onOpenVideo,
  refreshTrigger
}) {
  const [recentVideos, setRecentVideos] = useState([]);
  const [loadingVideos, setLoadingVideos] = useState(true);

  useEffect(() => {
    if (!isActive) return undefined;
    let cancelled = false;
    const loadVideos = () => {
      fetchVideos()
        .then((list) => {
          if (!cancelled) setRecentVideos(Array.isArray(list) ? list.slice(0, 4) : []);
        })
        .catch((error) => {
          if (!cancelled) console.error('Failed to load dashboard videos:', error);
        })
        .finally(() => {
          if (!cancelled) setLoadingVideos(false);
        });
    };
    const unsubscribe = subscribeToDataChanges(
      ['videos', 'video-status'],
      (resource, payload) => {
        if (resource !== 'video-status') {
          loadVideos();
          return;
        }
        if (payload?.videoId == null || !payload.status) return;
        setRecentVideos((current) => {
          let changed = false;
          const next = current.map((video) => {
            if (
              Number(video.id) !== Number(payload.videoId) ||
              video.status === payload.status
            ) {
              return video;
            }
            changed = true;
            return { ...video, status: payload.status };
          });
          return changed ? next : current;
        });
      }
    );
    loadVideos();
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [isActive, refreshTrigger]);

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-[#172033] dark:text-white">Continue Learning</h2>
        {recentVideos.length > 0 && (
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('library')}
            className="text-xs font-medium text-[#2563EB] dark:text-indigo-400 hover:text-blue-700 dark:hover:text-indigo-300 cursor-pointer"
          >
            View all
          </button>
        )}
      </div>

      {loadingVideos ? (
        <div className="p-6 rounded-2xl bg-white dark:bg-[#111827] border border-[#E2E8F0] dark:border-slate-800/80 text-center text-xs text-[#64748B] dark:text-slate-400">
          Loading your lectures…
        </div>
      ) : recentVideos.length === 0 ? (
        <div className="p-6 rounded-2xl bg-white dark:bg-[#111827] border border-[#E2E8F0] dark:border-slate-800/80 text-center space-y-3">
          <Film className="w-8 h-8 text-[#64748B] dark:text-slate-600 mx-auto" />
          <p className="text-xs text-[#475569] dark:text-slate-400">No lectures uploaded yet.</p>
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('upload')}
            className="px-4 py-2.5 rounded-xl bg-[#2563EB] dark:bg-indigo-600 hover:bg-blue-700 dark:hover:bg-indigo-500 text-white text-xs font-semibold transition cursor-pointer min-h-[44px]"
          >
            Upload a Video
          </button>
        </div>
      ) : (
        <div className="space-y-2.5">
          {recentVideos.map((video) => (
            <RecentVideoCard
              key={video.id}
              video={video}
              onOpen={onOpenVideo}
            />
          ))}
        </div>
      )}
    </section>
  );
});

export default function Dashboard({
  onNavigate,
  onVideoSelect,
  externalVideoId = null,
  externalQuestion = null,
  externalSeekTimestamp = null,
  isActive = true
}) {
  const { user } = useAuth();
  const [currentVideoTimestamp, setCurrentVideoTimestamp] = useState(null);
  const [selectedVideoId, setSelectedVideoId] = useState(externalVideoId);
  const [statsRefreshKey, setStatsRefreshKey] = useState(0);
  const [showMobilePlayer, setShowMobilePlayer] = useState(Boolean(externalVideoId));

  const initials = user?.full_name
    ? user.full_name
        .split(' ')
        .map((w) => w[0])
        .join('')
        .toUpperCase()
        .slice(0, 2)
    : 'U';

  useEffect(() => {
    if (externalVideoId) {
      setSelectedVideoId(externalVideoId);
      setShowMobilePlayer(true);
    }
  }, [externalVideoId]);

  useEffect(() => {
    if (externalSeekTimestamp) {
      if (externalSeekTimestamp.videoId) {
        setSelectedVideoId(Number(externalSeekTimestamp.videoId));
      }
      setCurrentVideoTimestamp(externalSeekTimestamp);
      setShowMobilePlayer(true);
      document.getElementById('video-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [externalSeekTimestamp]);

  const handleSeek = (timestampSeconds, targetVideoId = selectedVideoId) => {
    if (
      typeof timestampSeconds !== 'number' ||
      !Number.isFinite(timestampSeconds) ||
      timestampSeconds < 0
    ) {
      return;
    }

    const parsedVideoId = targetVideoId ? Number(targetVideoId) : null;
    const resolvedVideoId =
      parsedVideoId !== null && Number.isFinite(parsedVideoId) && parsedVideoId > 0
        ? parsedVideoId
        : null;
    if (resolvedVideoId !== null) {
      if (Number(selectedVideoId) !== resolvedVideoId) {
        setSelectedVideoId(resolvedVideoId);
        if (onVideoSelect) onVideoSelect(resolvedVideoId);
      }
    }
    setCurrentVideoTimestamp({
      videoId: resolvedVideoId,
      seconds: timestampSeconds,
      id: Date.now(),
    });
    document.getElementById('video-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleVideoSelect = (videoId) => {
    setSelectedVideoId(videoId);
    if (onVideoSelect) onVideoSelect(videoId);
  };

  const handleActionCompleted = () => {
    setStatsRefreshKey((k) => k + 1);
  };

  const handleOpenVideoOnMobile = useCallback((videoId) => {
    setSelectedVideoId(videoId);
    setShowMobilePlayer(true);
  }, []);

  return (
    <div className="p-3.5 sm:p-4 md:p-6 space-y-5 md:space-y-6 max-w-[1600px] mx-auto w-full">
      {/* ─── MOBILE HOME DASHBOARD (< lg) ─── */}
      <div className="lg:hidden space-y-5">
        {/* 1. Compact Mobile Top Header */}
        <header className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center text-white shadow-md shadow-indigo-500/20 shrink-0">
              <GraduationCap className="w-5 h-5" />
            </div>
            <span className="font-bold text-white text-base tracking-tight truncate">
              LearnLens AI
            </span>
          </div>
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('settings')}
            aria-label="Open profile and settings"
            className="w-9 h-9 rounded-full bg-gradient-to-tr from-purple-600 to-indigo-600 flex items-center justify-center text-white font-bold text-xs shadow-sm shrink-0 cursor-pointer"
          >
            {initials}
          </button>
        </header>

        {/* 2. Welcome Section */}
        <section className="space-y-1">
          <h1 className="text-xl font-bold text-white tracking-tight leading-snug">
            What do you want to learn today?
          </h1>
          <p className="text-xs text-slate-400">
            Turn your lectures into interactive learning.
          </p>
        </section>

        {/* 3. Two Prominent Quick Action Cards */}
        <section className="grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={() => onNavigate && onNavigate('upload')}
            className="flex flex-col justify-between p-4 rounded-2xl bg-white dark:bg-[#111827] hover:bg-[#F8FAFC] dark:hover:bg-[#151e30] border border-[#E2E8F0] dark:border-slate-800/90 text-left transition cursor-pointer min-h-[112px] shadow-sm dark:shadow-none"
          >
            <div className="w-10 h-10 rounded-xl bg-[#EEF2FF] dark:bg-indigo-500/15 text-[#2563EB] dark:text-indigo-400 flex items-center justify-center mb-3">
              <Upload className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#172033] dark:text-white">Upload Video</p>
              <p className="text-[11px] text-[#475569] dark:text-slate-400 mt-0.5 leading-snug">
                Learn from your own lectures.
              </p>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onNavigate && onNavigate('youtube')}
            className="flex flex-col justify-between p-4 rounded-2xl bg-white dark:bg-[#111827] hover:bg-[#F8FAFC] dark:hover:bg-[#151e30] border border-[#E2E8F0] dark:border-slate-800/90 text-left transition cursor-pointer min-h-[112px] shadow-sm dark:shadow-none"
          >
            <div className="w-10 h-10 rounded-xl bg-[#FEF2F2] dark:bg-rose-500/15 text-[#DC2626] dark:text-rose-400 flex items-center justify-center mb-3">
              <Youtube className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-[#172033] dark:text-white">YouTube</p>
              <p className="text-[11px] text-[#475569] dark:text-slate-400 mt-0.5 leading-snug">
                Learn from online videos.
              </p>
            </div>
          </button>
        </section>

        {/* 4. AI Learning Assistant Card */}
        <section
          onClick={() => onNavigate && onNavigate('assistant', selectedVideoId)}
          className="p-4 rounded-2xl bg-white dark:bg-[#111827] border border-[#C7D2FE] dark:border-indigo-500/30 shadow-sm space-y-3 cursor-pointer hover:border-[#2563EB] dark:hover:border-indigo-500/50 transition"
        >
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#EEF2FF] dark:bg-indigo-600/20 border border-[#C7D2FE] dark:border-indigo-500/30 text-[#2563EB] dark:text-indigo-400 flex items-center justify-center shrink-0">
              <Sparkles className="w-5 h-5" />
            </div>
            <div className="min-w-0 flex-1">
              <h2 className="text-sm font-bold text-[#172033] dark:text-white">AI Learning Assistant</h2>
              <p className="text-xs text-[#475569] dark:text-slate-400 mt-0.5 leading-relaxed">
                Ask questions, understand concepts and learn from your lectures.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onNavigate && onNavigate('assistant', selectedVideoId);
            }}
            className="w-full py-2.5 px-4 rounded-xl bg-[#2563EB] dark:bg-indigo-600 hover:bg-blue-700 dark:hover:bg-indigo-500 text-white text-xs font-semibold flex items-center justify-center gap-2 transition cursor-pointer min-h-[44px]"
          >
            <span>Open Assistant</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </section>

        {/* 5. Continue Learning Section */}
        <RecentVideosSection
          isActive={isActive}
          onNavigate={onNavigate}
          onOpenVideo={handleOpenVideoOnMobile}
          refreshTrigger={statsRefreshKey}
        />

        {/* 6. Additional Quick Access */}
        <section className="space-y-2.5">
          <h2 className="text-sm font-bold text-[#172033] dark:text-white">Quick Access</h2>
          <div className="grid grid-cols-3 gap-2.5">
            <button
              type="button"
              onClick={() => onNavigate && onNavigate('notes')}
              className="flex flex-col items-center justify-center gap-1.5 p-3 rounded-2xl bg-white dark:bg-[#111827] hover:bg-[#F8FAFC] dark:hover:bg-[#151e30] border border-[#E2E8F0] dark:border-slate-800/80 text-center transition cursor-pointer min-h-[76px] shadow-sm dark:shadow-none"
            >
              <FileText className="w-5 h-5 text-[#059669] dark:text-emerald-400" />
              <span className="text-xs font-medium text-[#172033] dark:text-slate-200">Study Notes</span>
            </button>
            <button
              type="button"
              onClick={() => onNavigate && onNavigate('quiz')}
              className="flex flex-col items-center justify-center gap-1.5 p-3 rounded-2xl bg-white dark:bg-[#111827] hover:bg-[#F8FAFC] dark:hover:bg-[#151e30] border border-[#E2E8F0] dark:border-slate-800/80 text-center transition cursor-pointer min-h-[76px] shadow-sm dark:shadow-none"
            >
              <Trophy className="w-5 h-5 text-[#D97706] dark:text-amber-400" />
              <span className="text-xs font-medium text-[#172033] dark:text-slate-200">Quizzes</span>
            </button>
            <button
              type="button"
              onClick={() => onNavigate && onNavigate('library')}
              className="flex flex-col items-center justify-center gap-1.5 p-3 rounded-2xl bg-white dark:bg-[#111827] hover:bg-[#F8FAFC] dark:hover:bg-[#151e30] border border-[#E2E8F0] dark:border-slate-800/80 text-center transition cursor-pointer min-h-[76px] shadow-sm dark:shadow-none"
            >
              <Library className="w-5 h-5 text-[#2563EB] dark:text-indigo-400" />
              <span className="text-xs font-medium text-[#172033] dark:text-slate-200">Video Library</span>
            </button>
          </div>
        </section>

        {/* Mobile Video Learning Player (shown when a user taps a video) */}
        {showMobilePlayer && (
          <section className="pt-2">
            <VideoSection
              isActive={isActive}
              onSeekTimestamp={handleSeek}
              seekTimestamp={currentVideoTimestamp}
              onVideoSelect={handleVideoSelect}
              onVideoDeleted={handleActionCompleted}
              onNavigate={onNavigate}
              externalVideoId={selectedVideoId}
            />
          </section>
        )}
      </div>

      {/* ─── DESKTOP DASHBOARD (lg+) ─── */}
      <div className="hidden lg:block space-y-6">
        <section>
          <StatsCards refreshTrigger={statsRefreshKey} onNavigate={onNavigate} />
        </section>

        <section id="video-section" className="grid grid-cols-12 gap-6 items-stretch">
          <div className="col-span-7 flex flex-col min-w-0">
            <VideoSection
              isActive={isActive}
              onSeekTimestamp={handleSeek}
              seekTimestamp={currentVideoTimestamp}
              onVideoSelect={handleVideoSelect}
              onVideoDeleted={handleActionCompleted}
              onNavigate={onNavigate}
              externalVideoId={externalVideoId}
            />
          </div>
          <div className="col-span-5 flex flex-col min-w-0">
            <AIAssistant
              videoId={selectedVideoId}
              onSeekTimestamp={handleSeek}
              onMessageSent={handleActionCompleted}
              externalQuestion={externalQuestion}
            />
          </div>
        </section>

        <section className="grid grid-cols-3 gap-6 items-stretch">
          <StudyNotesCard
            videoId={selectedVideoId}
            onSeekTimestamp={handleSeek}
            onViewAll={() => onNavigate && onNavigate('notes')}
          />
          <QuizCard
            videoId={selectedVideoId}
            onViewAll={() => onNavigate && onNavigate('quiz')}
          />
          <QuickActionsCard
            videoId={selectedVideoId}
            onNavigate={onNavigate}
            onActionComplete={handleActionCompleted}
          />
        </section>
      </div>
    </div>
  );
}
