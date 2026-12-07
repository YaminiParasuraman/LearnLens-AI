import React, { useState, useCallback, useEffect } from 'react';
import { useAuth } from './contexts/AuthContext';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';
import Sidebar from './components/sidebar/Sidebar';
import TopNav from './components/navigation/TopNav';
import MobileBottomNav from './components/navigation/MobileBottomNav';
import Dashboard from './pages/Dashboard';
import VideoLibraryPage from './pages/VideoLibraryPage';
import AIAssistantPage from './pages/AIAssistantPage';
import UploadPage from './pages/UploadPage';
import YouTubePage from './pages/YouTubePage';
import StudyNotesPage from './pages/StudyNotesPage';
import QuizPage from './pages/QuizPage';
import HistoryPage from './pages/HistoryPage';
import SettingsPage from './pages/SettingsPage';
import { notifyDataChanged } from './services/api';

// ─── Loading Screen ──────────────────────────────────────

function LoadingScreen() {
  return (
    <div className="min-h-screen bg-[#F6F8FC] dark:bg-[#0b0f19] flex items-center justify-center">
      <div className="flex flex-col items-center gap-4">
        <div className="w-12 h-12 border-4 border-[#2563EB] dark:border-indigo-500 border-t-transparent rounded-full animate-spin" />
        <p className="text-[#475569] dark:text-slate-400 text-sm font-medium">Loading LearnLens AI…</p>
      </div>
    </div>
  );
}

// ─── Main Application ────────────────────────────────────

export default function App() {
  const { user, loading } = useAuth();
  const [authPage, setAuthPage] = useState('login'); // 'login' or 'register'
  const [activeTab, setActiveTab] = useState('dashboard');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const [navSelectedVideoId, setNavSelectedVideoId] = useState(null);
  const [navQuestion, setNavQuestion] = useState(null);
  const [navSeekTimestamp, setNavSeekTimestamp] = useState(null);

  const handleSeekFromAssistant = useCallback((videoId, seconds) => {
    const targetSeconds = Number(seconds);
    if (!Number.isFinite(targetSeconds) || targetSeconds < 0) return;
    const parsedVideoId = videoId ? Number(videoId) : null;
    const targetVideoId =
      parsedVideoId !== null && Number.isFinite(parsedVideoId) && parsedVideoId > 0
        ? parsedVideoId
        : null;
    if (targetVideoId !== null) {
      setNavSelectedVideoId(targetVideoId);
    }
    setNavSeekTimestamp({ videoId: targetVideoId, seconds: targetSeconds, id: Date.now() });
    setActiveTab('dashboard');
    setSidebarOpen(false);
  }, []);

  const handleAskFromNav = useCallback((question) => {
    setNavQuestion({ text: question, id: Date.now() });
    setActiveTab('dashboard');
  }, []);

  const handleUploadComplete = useCallback((video) => {
    if (video?.id != null) {
      setNavSelectedVideoId(Number(video.id));
    }
    setRefreshKey((k) => k + 1);
    setActiveTab('dashboard');
  }, []);

  const handleSelectTab = useCallback((tab, videoId = null) => {
    if (videoId) {
      setNavSelectedVideoId(videoId);
    }
    setActiveTab(tab);
    setSidebarOpen(false); // close mobile drawer on navigation
  }, []);

  useEffect(() => {
    if (!user?.id) return undefined;

    let lastRefreshAt = 0;
    const refreshVisibleData = () => {
      if (document.visibilityState !== 'visible') return;
      const now = Date.now();
      if (now - lastRefreshAt < 1000) return;
      lastRefreshAt = now;
      notifyDataChanged('*');
    };
    window.addEventListener('focus', refreshVisibleData);
    document.addEventListener('visibilitychange', refreshVisibleData);

    return () => {
      window.removeEventListener('focus', refreshVisibleData);
      document.removeEventListener('visibilitychange', refreshVisibleData);
    };
  }, [user?.id]);

  if (loading) return <LoadingScreen />;

  // Unauthenticated view: show Login or Register page
  if (!user) {
    if (authPage === 'register') {
      return <RegisterPage onNavigate={setAuthPage} />;
    }
    return <LoginPage onNavigate={setAuthPage} />;
  }

  // Authenticated view: keep core stateful pages mounted to preserve state & conversations
  const renderOtherPage = () => {
    switch (activeTab) {
      case 'library':
        return (
          <VideoLibraryPage
            key={`${user?.id}-${refreshKey}`}
            onOpenVideo={(videoId) => handleSelectTab('dashboard', videoId)}
            onNavigate={handleSelectTab}
          />
        );
      case 'upload':
        return <UploadPage key={user?.id} onUploadComplete={handleUploadComplete} />;
      case 'youtube':
        return <YouTubePage key={user?.id} onVideoAdded={handleUploadComplete} />;
      case 'notes':
        return <StudyNotesPage key={user?.id} onSelectTab={handleSelectTab} />;
      case 'quiz':
        return <QuizPage key={user?.id} onSelectTab={handleSelectTab} />;
      case 'history':
        return <HistoryPage key={user?.id} onSelectTab={handleSelectTab} />;
      case 'settings':
        return <SettingsPage key={user?.id} onSelectTab={handleSelectTab} />;
      default:
        return (
          <div className="p-10 text-center text-slate-400">
            <h2 className="text-xl font-bold text-white capitalize mb-2">
              {activeTab.replace('-', ' ')}
            </h2>
            <p className="text-sm">This section is part of the future module roadmap.</p>
          </div>
        );
    }
  };

  return (
    /* Root: full dynamic viewport height, no page-level overflow */
    <div className="h-[100dvh] bg-[#F6F8FC] dark:bg-[#0b0f19] text-[#172033] dark:text-slate-100 flex overflow-hidden">

      {/* ── Mobile sidebar overlay backdrop ── */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* ── Left Sidebar ── */}
      {/* Desktop: always visible. Mobile: slide-in drawer over content. */}
      <div className={`
        fixed inset-y-0 left-0 z-40 lg:static lg:z-auto
        transform transition-transform duration-200 ease-in-out
        ${sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}
      `}>
        <Sidebar activeTab={activeTab} onSelectTab={handleSelectTab} />
      </div>

      {/* ── Main Content Column ── */}
      <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">

        {/* Sticky top navigation */}
        <TopNav
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onSelectTab={handleSelectTab}
          onSelectVideo={setNavSelectedVideoId}
          onAskQuestion={handleAskFromNav}
          onMenuToggle={() => setSidebarOpen((v) => !v)}
        />

        {/* Scrollable page area — single scroll container for the whole app */}
        <main className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden pb-20 lg:pb-0">
          <div className={activeTab === 'dashboard' ? 'block transition-opacity duration-150' : 'hidden'}>
            <Dashboard
              key={user?.id}
              isActive={activeTab === 'dashboard'}
              onNavigate={handleSelectTab}
              onVideoSelect={setNavSelectedVideoId}
              externalVideoId={navSelectedVideoId}
              externalQuestion={navQuestion}
              externalSeekTimestamp={navSeekTimestamp}
            />
          </div>
          <div className={activeTab === 'assistant' ? 'block h-full min-h-0 transition-opacity duration-150' : 'hidden'}>
            <AIAssistantPage
              key={user?.id}
              initialVideoId={navSelectedVideoId}
              onVideoSelect={setNavSelectedVideoId}
              initialQuestion={navQuestion}
              onBack={() => handleSelectTab('dashboard')}
              onSeekVideo={handleSeekFromAssistant}
            />
          </div>
          {activeTab !== 'dashboard' && activeTab !== 'assistant' && (
            <div key={activeTab} className="transition-opacity duration-150">
              {renderOtherPage()}
            </div>
          )}
        </main>

        {/* Mobile-only fixed bottom navigation */}
        <MobileBottomNav activeTab={activeTab} onSelectTab={handleSelectTab} />
      </div>
    </div>
  );
}
