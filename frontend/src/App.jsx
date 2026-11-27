import React, { useState, useCallback } from 'react';
import { useAuth } from './contexts/AuthContext';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';
import Sidebar from './components/sidebar/Sidebar';
import TopNav from './components/navigation/TopNav';
import Dashboard from './pages/Dashboard';
import UploadPage from './pages/UploadPage';
import YouTubePage from './pages/YouTubePage';
import StudyNotesPage from './pages/StudyNotesPage';
import QuizPage from './pages/QuizPage';
import HistoryPage from './pages/HistoryPage';
import SettingsPage from './pages/SettingsPage';

// ─── Loading Screen ──────────────────────────────────────

function LoadingScreen() {
  return (
    <div className="min-h-screen bg-[#0b0f19] flex items-center justify-center">
      <div className="flex flex-col items-center gap-4">
        <div className="w-12 h-12 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin" />
        <p className="text-slate-400 text-sm font-medium">Loading LearnLens AI…</p>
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

  const handleAskFromNav = useCallback((question) => {
    setNavQuestion({ text: question, id: Date.now() });
    setActiveTab('dashboard');
  }, []);

  const handleUploadComplete = useCallback(() => {
    setRefreshKey((k) => k + 1);
    setActiveTab('dashboard');
  }, []);

  const handleSelectTab = useCallback((tab) => {
    setActiveTab(tab);
    setSidebarOpen(false); // close mobile drawer on navigation
  }, []);

  if (loading) return <LoadingScreen />;

  // Unauthenticated view: show Login or Register page
  if (!user) {
    if (authPage === 'register') {
      return <RegisterPage onNavigate={setAuthPage} />;
    }
    return <LoginPage onNavigate={setAuthPage} />;
  }

  // Authenticated view: show application pages
  const renderPage = () => {
    switch (activeTab) {
      case 'dashboard':
      case 'assistant':
        return (
          <Dashboard
            key={`${user?.id}-${refreshKey}`}
            onNavigate={handleSelectTab}
            externalVideoId={navSelectedVideoId}
            externalQuestion={navQuestion}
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
    /* Root: full viewport height, no page-level overflow */
    <div className="h-screen bg-[#0b0f19] text-slate-100 flex overflow-hidden">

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
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">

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
        <main className="flex-1 overflow-y-auto overflow-x-hidden">
          {renderPage()}
        </main>

      </div>
    </div>
  );
}
