import React, { useState } from 'react';
import StatsCards from '../components/stats/StatsCards';
import VideoSection from '../components/video/VideoSection';
import AIAssistant from '../components/assistant/AIAssistant';
import StudyNotesCard from '../components/notes/StudyNotesCard';
import QuizCard from '../components/quiz/QuizCard';
import QuickActionsCard from '../components/actions/QuickActionsCard';

export default function Dashboard({ onNavigate, externalVideoId = null, externalQuestion = null }) {
  const [currentVideoTimestamp, setCurrentVideoTimestamp] = useState(0);
  const [selectedVideoId, setSelectedVideoId] = useState(externalVideoId);
  const [statsRefreshKey, setStatsRefreshKey] = useState(0);

  const handleSeek = (timestampSeconds) => {
    setCurrentVideoTimestamp(timestampSeconds);
  };

  const handleActionCompleted = () => {
    setStatsRefreshKey((k) => k + 1);
  };

  return (
    <div className="p-4 md:p-6 space-y-6 max-w-[1600px] mx-auto w-full">
      {/* 1. Dashboard Statistics Cards (4 cards) */}
      <section>
        <StatsCards refreshTrigger={statsRefreshKey} onNavigate={onNavigate} />
      </section>

      {/* 2. Main Middle Section: Left = Video Player & Transcript, Right = AI Learning Assistant */}
      <section id="video-section" className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {/* Video Player + Transcript / Frames */}
        <div className="lg:col-span-7 flex flex-col min-w-0">
          <VideoSection
            onSeekTimestamp={handleSeek}
            seekTimestamp={currentVideoTimestamp}
            onVideoSelect={setSelectedVideoId}
            onVideoDeleted={handleActionCompleted}
            externalVideoId={externalVideoId}
          />
        </div>

        {/* AI Learning Assistant with RAG evidence and teacher's explanation */}
        <div className="lg:col-span-5 flex flex-col min-w-0">
          <AIAssistant
            videoId={selectedVideoId}
            onSeekTimestamp={handleSeek}
            onMessageSent={handleActionCompleted}
            externalQuestion={externalQuestion}
          />
        </div>
      </section>

      {/* 3. Bottom Row: Study Notes, Quiz Generator, Quick Actions */}
      <section className="grid grid-cols-1 md:grid-cols-3 gap-6 items-stretch">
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
  );
}

