import React, { useState, useRef, useEffect } from 'react';
import { Search, Bell, ChevronDown, LogOut, Video, Sparkles, CheckCircle2, Clock, AlertCircle, Menu, X, User, Settings, FileText, Film, Loader2 } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { usePreferences } from '../../contexts/PreferencesContext';
import { fetchVideos, searchContent, subscribeToDataChanges } from '../../services/api';
import ThemeToggle from '../common/ThemeToggle';

export default function TopNav({ searchQuery = '', onSearchChange, onSelectTab, onSelectVideo, onAskQuestion, onMenuToggle }) {
  const { user, logout } = useAuth();
  const { preferences } = usePreferences();
  const [showDropdown, setShowDropdown] = useState(false);
  const [showSearchDropdown, setShowSearchDropdown] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const [hasUnreadNotifications, setHasUnreadNotifications] = useState(false);
  const [videos, setVideos] = useState([]);
  const [searchResults, setSearchResults] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const dropdownRef = useRef(null);
  const searchRef = useRef(null);
  const notifRef = useRef(null);

  // Close dropdowns on outside click
  useEffect(() => {
    function handleClickOutside(e) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setShowDropdown(false);
      }
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        setShowSearchDropdown(false);
      }
      if (notifRef.current && !notifRef.current.contains(e.target)) {
        setShowNotifications(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Load videos for search & notifications
  useEffect(() => {
    let cancelled = false;
    const loadVideos = () => {
      fetchVideos()
        .then((list) => {
          if (cancelled) return;
          const items = Array.isArray(list) ? list : [];
          setVideos(items);
          setHasUnreadNotifications(items.some((v) => v.status !== 'Completed'));
        })
        .catch(() => {});
    };
    loadVideos();
    const unsubscribe = subscribeToDataChanges('videos', loadVideos);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  // Debounced backend search across videos, transcripts, OCR, and notes
  useEffect(() => {
    const q = searchQuery.trim();
    if (!q) {
      setSearchResults([]);
      setSearchError(null);
      setSearchLoading(false);
      return;
    }

    let cancelled = false;
    const controller = new AbortController();
    setSearchLoading(true);
    setSearchError(null);
    const timer = setTimeout(async () => {
      try {
        const data = await searchContent(q, { signal: controller.signal });
        if (!cancelled) {
          setSearchResults(Array.isArray(data?.results) ? data.results : []);
        }
      } catch (err) {
        if (!cancelled) {
          setSearchError(err.message || 'Search failed');
          setSearchResults([]);
        }
      } finally {
        if (!cancelled) setSearchLoading(false);
      }
    }, 400);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [searchQuery]);

  const filteredVideos = searchQuery.trim()
    ? videos.filter((v) =>
        (v.title || '').toLowerCase().includes(searchQuery.trim().toLowerCase())
      )
    : videos.slice(0, 4);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    setShowSearchDropdown(false);
    if (onAskQuestion) {
      onAskQuestion(q);
    }
    if (onSearchChange) {
      onSearchChange('');
    }
  };

  const initials = user?.full_name
    ? user.full_name
        .split(' ')
        .map((w) => w[0])
        .join('')
        .toUpperCase()
        .slice(0, 2)
    : 'U';

  return (
    <header className="h-16 px-4 md:px-6 bg-white dark:bg-[#0b0f19] border-b border-[#E2E8F0] dark:border-slate-800/80 flex items-center justify-between gap-3 md:gap-4 shrink-0 z-30">
      {/* Mobile Hamburger Toggle */}
      {onMenuToggle && (
        <button
          type="button"
          onClick={onMenuToggle}
          aria-label="Toggle navigation menu"
          className="lg:hidden p-2 rounded-xl text-[#475569] dark:text-slate-400 hover:text-[#172033] dark:hover:text-white hover:bg-[#F1F5F9] dark:hover:bg-slate-800/60 transition cursor-pointer shrink-0"
        >
          <Menu className="w-5 h-5" />
        </button>
      )}

      {/* Search Bar */}
      <div className="flex-1 min-w-0 max-w-xl relative" ref={searchRef}>
        <form onSubmit={handleSearchSubmit} className="relative">
          <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-[#64748B] dark:text-slate-400">
            <Search className="w-4 h-4" />
          </div>
          <input
            type="text"
            value={searchQuery}
            onFocus={() => setShowSearchDropdown(true)}
            onChange={(e) => {
              onSearchChange && onSearchChange(e.target.value);
              setShowSearchDropdown(true);
            }}
            placeholder="Search videos or ask AI..."
            aria-label="Search videos or ask AI"
            className="w-full pl-10 pr-8 py-2 bg-[#F8FAFC] dark:bg-[#121829] border border-[#CBD5E1] dark:border-slate-800/90 rounded-xl text-sm text-[#172033] dark:text-slate-200 placeholder-[#64748B] dark:placeholder-slate-500 focus:outline-none focus:bg-white dark:focus:bg-[#121829] focus:border-[#2563EB] dark:focus:border-indigo-500/70 focus:ring-1 focus:ring-[#2563EB]/30 dark:focus:ring-indigo-500/50 transition-all shadow-sm dark:shadow-inner"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => {
                onSearchChange && onSearchChange('');
                setShowSearchDropdown(false);
              }}
              aria-label="Clear search"
              className="absolute inset-y-0 right-0 pr-3 flex items-center text-[#64748B] dark:text-slate-400 hover:text-[#172033] dark:hover:text-slate-200 transition cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </form>

        {/* Search Results & Ask AI Dropdown */}
        {showSearchDropdown && (searchQuery.trim() || filteredVideos.length > 0) && (
          <div className="absolute left-0 right-0 min-w-[240px] max-w-[calc(100vw-2rem)] mt-2 bg-white dark:bg-[#121829] border border-[#E2E8F0] dark:border-slate-700/80 rounded-xl shadow-lg dark:shadow-2xl dark:shadow-black/50 py-2 z-50 max-h-80 overflow-y-auto">
            {searchQuery.trim() && (
              <button
                type="button"
                onClick={handleSearchSubmit}
                className="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm text-[#3730A3] dark:text-indigo-300 hover:bg-[#EEF2FF] dark:hover:bg-indigo-600/20 hover:text-[#172033] dark:hover:text-white transition text-left border-b border-[#E2E8F0] dark:border-slate-800/80 cursor-pointer"
              >
                <Sparkles className="w-4 h-4 text-[#2563EB] dark:text-indigo-400 shrink-0" />
                <span className="truncate">
                  Ask AI Assistant: <strong className="text-[#172033] dark:text-white">"{searchQuery.trim()}"</strong>
                </span>
              </button>
            )}

            {searchQuery.trim() ? (
              searchLoading ? (
                <div className="px-4 py-4 flex items-center gap-2 text-xs text-[#64748B] dark:text-slate-400">
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-[#2563EB] dark:text-indigo-400" />
                  <span>Searching videos, transcripts &amp; notes...</span>
                </div>
              ) : searchError ? (
                <p className="px-4 py-3 text-xs text-[#DC2626] dark:text-red-400">{searchError}</p>
              ) : searchResults.length > 0 ? (
                <div className="py-1">
                  <p className="px-4 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-500">
                    Search Results ({searchResults.length})
                  </p>
                  {searchResults.map((r, idx) => (
                    <button
                      key={`${r.type}-${r.video_id}-${idx}`}
                      type="button"
                      onClick={() => {
                        setShowSearchDropdown(false);
                        onSelectVideo && onSelectVideo(r.video_id);
                        onSelectTab && onSelectTab('dashboard');
                        onSearchChange && onSearchChange('');
                      }}
                      className="w-full flex items-start justify-between gap-3 px-4 py-2 text-sm text-[#475569] dark:text-slate-300 hover:bg-[#F8FAFC] dark:hover:bg-slate-800/70 hover:text-[#172033] dark:hover:text-white transition text-left cursor-pointer"
                    >
                      <div className="flex items-start gap-2.5 min-w-0">
                        {r.type === 'video' ? (
                          <Video className="w-4 h-4 text-[#7C3AED] dark:text-purple-400 shrink-0 mt-0.5" />
                        ) : r.type === 'ocr' ? (
                          <Film className="w-4 h-4 text-[#D97706] dark:text-amber-400 shrink-0 mt-0.5" />
                        ) : r.type === 'note' ? (
                          <FileText className="w-4 h-4 text-[#059669] dark:text-emerald-400 shrink-0 mt-0.5" />
                        ) : (
                          <Clock className="w-4 h-4 text-[#2563EB] dark:text-blue-400 shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0">
                          <p className="text-xs font-medium text-[#172033] dark:text-white truncate">{r.video_title}</p>
                          <p className="text-[11px] text-[#64748B] dark:text-slate-400 truncate">{r.preview}</p>
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {r.timestamp_formatted && (
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#EFF6FF] dark:bg-blue-950/70 text-[#1D4ED8] dark:text-blue-300 border border-[#BFDBFE] dark:border-blue-800/40">
                            {r.timestamp_formatted}
                          </span>
                        )}
                        <span className="text-[9px] uppercase px-1.5 py-0.5 rounded bg-[#F1F5F9] dark:bg-slate-800 text-[#475569] dark:text-slate-400">
                          {r.type}
                        </span>
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <p className="px-4 py-3 text-xs text-[#64748B] dark:text-slate-400">No matching content found.</p>
              )
            ) : filteredVideos.length > 0 ? (
              <div className="py-1">
                <p className="px-4 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-500">
                  {searchQuery.trim() ? 'Matching Videos' : 'Recent Videos'}
                </p>
                {filteredVideos.map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => {
                      setShowSearchDropdown(false);
                      onSelectVideo && onSelectVideo(v.id);
                      onSelectTab && onSelectTab('dashboard');
                      onSearchChange && onSearchChange('');
                    }}
                    className="w-full flex items-center justify-between gap-3 px-4 py-2 text-sm text-[#475569] dark:text-slate-300 hover:bg-[#F8FAFC] dark:hover:bg-slate-800/70 hover:text-[#172033] dark:hover:text-white transition text-left cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <Video className="w-4 h-4 text-[#7C3AED] dark:text-purple-400 shrink-0" />
                      <span className="truncate font-medium text-[#172033] dark:text-slate-200">{v.title}</span>
                    </div>
                    <span className="text-[10px] text-[#64748B] dark:text-slate-400 shrink-0">{v.status}</span>
                  </button>
                ))}
              </div>
            ) : (
              <p className="px-4 py-2.5 text-xs text-[#64748B] dark:text-slate-400">No matching videos found.</p>
            )}
          </div>
        )}
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Dark / Light Theme Toggle */}
        <ThemeToggle />

        {/* Notification Bell */}
        <div className="relative" ref={notifRef}>
          <button
            type="button"
            aria-label="Notifications"
            onClick={() => {
              setShowNotifications(!showNotifications);
              setHasUnreadNotifications(false);
            }}
            className="relative p-2 rounded-xl text-[#475569] dark:text-slate-400 hover:text-[#172033] dark:hover:text-slate-200 hover:bg-[#F1F5F9] dark:hover:bg-slate-800/60 transition cursor-pointer"
          >
            <Bell className="w-5 h-5" />
            {preferences.enableNotifications && hasUnreadNotifications && (
              <span className="absolute top-2 right-2 w-2 h-2 bg-[#2563EB] dark:bg-indigo-500 rounded-full ring-2 ring-white dark:ring-[#0b0f19]" />
            )}
          </button>

          {showNotifications && (
            <div className="absolute right-0 mt-2 w-80 max-w-[calc(100vw-2rem)] bg-white dark:bg-[#121829] border border-[#E2E8F0] dark:border-slate-700/80 rounded-xl shadow-lg dark:shadow-2xl dark:shadow-black/50 py-2 z-50">
              <div className="px-4 py-2 border-b border-[#E2E8F0] dark:border-slate-800/80 flex items-center justify-between">
                <span className="text-xs font-semibold text-[#172033] dark:text-white">Notifications</span>
                <span className="text-[10px] text-[#64748B] dark:text-slate-400">{videos.length} lectures</span>
              </div>
              <div className="max-h-64 overflow-y-auto divide-y divide-[#E2E8F0] dark:divide-slate-800/60">
                {videos.length === 0 ? (
                  <p className="px-4 py-4 text-xs text-[#64748B] dark:text-slate-400 text-center">
                    No recent lecture notifications.
                  </p>
                ) : (
                  videos.slice(0, 5).map((v) => (
                    <button
                      key={v.id}
                      type="button"
                      onClick={() => {
                        setShowNotifications(false);
                        onSelectVideo && onSelectVideo(v.id);
                        onSelectTab && onSelectTab('dashboard');
                      }}
                      className="w-full flex items-start gap-2.5 px-4 py-2.5 text-left hover:bg-[#F8FAFC] dark:hover:bg-slate-800/60 transition cursor-pointer"
                    >
                      {v.status === 'Completed' ? (
                        <CheckCircle2 className="w-4 h-4 text-[#059669] dark:text-emerald-400 shrink-0 mt-0.5" />
                      ) : v.status === 'Failed' ? (
                        <AlertCircle className="w-4 h-4 text-[#DC2626] dark:text-red-400 shrink-0 mt-0.5" />
                      ) : (
                        <Clock className="w-4 h-4 text-[#D97706] dark:text-amber-400 shrink-0 mt-0.5" />
                      )}
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-[#172033] dark:text-slate-200 truncate">{v.title}</p>
                        <p className="text-[11px] text-[#64748B] dark:text-slate-400">
                          Status: {v.status}
                        </p>
                      </div>
                    </button>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* User Profile Dropdown */}
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            onClick={() => setShowDropdown(!showDropdown)}
            title={user?.full_name || 'User'}
            aria-haspopup="menu"
            aria-expanded={showDropdown}
            className="flex items-center gap-2.5 pl-2 cursor-pointer select-none hover:opacity-80 transition"
          >
            <div className="w-9 h-9 rounded-full bg-gradient-to-tr from-[#7C3AED] to-[#2563EB] dark:from-purple-600 dark:to-indigo-600 flex items-center justify-center text-white font-bold text-sm shadow-md shadow-purple-600/20 dark:shadow-purple-600/30">
              {initials}
            </div>
            <span className="text-sm font-semibold text-[#172033] dark:text-slate-200 hidden sm:inline">
              {user?.full_name || 'User'}
            </span>
            <ChevronDown
              className={`w-3.5 h-3.5 text-[#64748B] dark:text-slate-400 transition-transform duration-200 ${
                showDropdown ? 'rotate-180' : ''
              }`}
            />
          </button>

          {/* Dropdown Menu */}
          {showDropdown && (
            <div
              role="menu"
              className="absolute right-0 mt-2 w-56 bg-white dark:bg-[#121829] border border-[#E2E8F0] dark:border-slate-700/80 rounded-xl shadow-lg dark:shadow-2xl dark:shadow-black/40 py-1.5 z-50 animate-in fade-in slide-in-from-top-2 duration-150"
            >
              {/* User Info */}
              <div className="px-4 py-2.5 border-b border-[#E2E8F0] dark:border-slate-700/50">
                <p className="text-sm font-semibold text-[#172033] dark:text-white truncate">
                  {user?.full_name || 'User'}
                </p>
                <p className="text-xs text-[#64748B] dark:text-slate-400 truncate">{user?.email}</p>
              </div>

              {/* Profile */}
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setShowDropdown(false);
                  onSelectTab && onSelectTab('settings');
                }}
                className="w-full flex items-center gap-3 px-4 py-2 text-sm text-[#475569] dark:text-slate-300 hover:bg-[#F8FAFC] dark:hover:bg-slate-800/60 hover:text-[#172033] dark:hover:text-white transition cursor-pointer text-left"
              >
                <User className="w-4 h-4 text-[#64748B] dark:text-slate-400" />
                <span>Profile</span>
              </button>

              {/* Settings */}
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setShowDropdown(false);
                  onSelectTab && onSelectTab('settings');
                }}
                className="w-full flex items-center gap-3 px-4 py-2 text-sm text-[#475569] dark:text-slate-300 hover:bg-[#F8FAFC] dark:hover:bg-slate-800/60 hover:text-[#172033] dark:hover:text-white transition cursor-pointer text-left"
              >
                <Settings className="w-4 h-4 text-[#64748B] dark:text-slate-400" />
                <span>Settings</span>
              </button>

              {/* Logout */}
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setShowDropdown(false);
                  logout();
                }}
                className="w-full flex items-center gap-3 px-4 py-2.5 text-sm text-[#DC2626] dark:text-red-400 hover:bg-[#FEF2F2] dark:hover:bg-red-500/10 transition cursor-pointer border-t border-[#E2E8F0] dark:border-slate-800/60 mt-1"
              >
                <LogOut className="w-4 h-4" />
                <span>Log Out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
