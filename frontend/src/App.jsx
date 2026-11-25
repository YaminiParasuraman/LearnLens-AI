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
  const [searchQuery, setSearchQuery] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);

  const handleUploadComplete = useCallback(() => {
    // Trigger dashboard refresh after upload or adding video
    setRefreshKey((k) => k + 1);
    // Switch to dashboard to show the new video
    setActiveTab('dashboard');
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
        return <Dashboard key={`${user?.id}-${refreshKey}`} onNavigate={setActiveTab} />;
      case 'upload':
        return <UploadPage key={user?.id} onUploadComplete={handleUploadComplete} />;
      case 'youtube':
        return <YouTubePage key={user?.id} onVideoAdded={handleUploadComplete} />;
      case 'notes':
        return <StudyNotesPage key={user?.id} onSelectTab={setActiveTab} />;
      case 'quiz':
        return <QuizPage key={user?.id} onSelectTab={setActiveTab} />;
      case 'history':
        return <HistoryPage key={user?.id} onSelectTab={setActiveTab} />;
      case 'settings':
        return <SettingsPage key={user?.id} onSelectTab={setActiveTab} />;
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
    <div className="min-h-screen bg-[#0b0f19] text-slate-100 flex">
      {/* Left Sidebar */}
      <Sidebar activeTab={activeTab} onSelectTab={setActiveTab} />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Navigation with live user info & logout */}
        <TopNav searchQuery={searchQuery} onSearchChange={setSearchQuery} onSelectTab={setActiveTab} />

        {/* Pages */}
        <main className="flex-1 overflow-y-auto">
          {renderPage()}
        </main>
      </div>
    </div>
  );
}
