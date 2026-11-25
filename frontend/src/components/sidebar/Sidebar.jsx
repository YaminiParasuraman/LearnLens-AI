import React from 'react';
import {
  GraduationCap,
  LayoutDashboard,
  Sparkles,
  Upload,
  Youtube,
  FileText,
  Trophy,
  MessageSquare,
  Settings,
  Lightbulb,
  LogOut
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';

const navItems = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, active: true },
  { id: 'assistant', label: 'AI Assistant', icon: Sparkles },
  { id: 'upload', label: 'Upload Video', icon: Upload },
  { id: 'youtube', label: 'YouTube Video', icon: Youtube },
  { id: 'notes', label: 'Study Notes', icon: FileText },
  { id: 'quiz', label: 'Quiz Generator', icon: Trophy },
  { id: 'history', label: 'Conversation History', icon: MessageSquare },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({ activeTab = 'dashboard', onSelectTab }) {
  const { user, logout } = useAuth();

  const initials = user?.full_name
    ? user.full_name
        .split(' ')
        .map((w) => w[0])
        .join('')
        .toUpperCase()
        .slice(0, 2)
    : 'U';

  return (
    <aside className="w-64 bg-[#0d121f] border-r border-slate-800/80 flex flex-col justify-between shrink-0 min-h-screen p-4 text-slate-300 select-none">
      <div>
        {/* Brand / Logo */}
        <div className="flex items-center gap-3 px-2 py-3 mb-6">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center text-white shadow-md shadow-indigo-500/20">
            <GraduationCap className="w-6 h-6" />
          </div>
          <div>
            <h1 className="font-bold text-white text-base leading-tight tracking-wide">Video RAG</h1>
            <p className="text-xs text-slate-400 font-medium">Learning Assistant</p>
          </div>
        </div>

        {/* Navigation List */}
        <nav className="space-y-1.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = (item.id === activeTab);
            return (
              <button
                key={item.id}
                onClick={() => onSelectTab && onSelectTab(item.id)}
                className={`w-full flex items-center gap-3.5 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all duration-150 cursor-pointer ${
                  isActive
                    ? 'bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 text-white shadow-lg shadow-indigo-600/25'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                }`}
              >
                <Icon className={`w-4 h-4 ${isActive ? 'text-white' : 'text-slate-400'}`} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="space-y-4">
        {/* User Card with Quick Profile & Logout */}
        <div className="p-3 rounded-2xl bg-[#121829] border border-slate-800/90 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => onSelectTab && onSelectTab('settings')}
            className="flex items-center gap-2.5 min-w-0 text-left cursor-pointer hover:opacity-85 transition"
          >
            <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-purple-600 to-indigo-600 flex items-center justify-center text-white font-bold text-xs shrink-0 shadow-md shadow-purple-600/30">
              {initials}
            </div>
            <div className="min-w-0">
              <p className="text-xs font-semibold text-white truncate leading-tight">
                {user?.full_name || 'Student'}
              </p>
              <p className="text-[10px] text-slate-400 truncate leading-tight">
                {user?.email || 'Settings'}
              </p>
            </div>
          </button>
          
          <button
            type="button"
            onClick={logout}
            title="Log Out"
            className="p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-500/10 transition cursor-pointer shrink-0"
            aria-label="Log Out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>

        {/* Bottom Promo Card */}
        <div className="relative rounded-2xl p-4 overflow-hidden border border-indigo-900/40 bg-gradient-to-b from-[#161c33] to-[#12162b] shadow-lg">
          <div className="absolute -right-6 -bottom-6 w-28 h-28 bg-indigo-600/20 rounded-full blur-2xl pointer-events-none" />

          <div className="flex items-start gap-3 relative z-10 mb-2">
            <div className="w-8 h-8 rounded-xl bg-amber-500/20 border border-amber-500/30 flex items-center justify-center shrink-0 text-amber-400">
              <Lightbulb className="w-4 h-4" />
            </div>
            <div>
              <h4 className="font-semibold text-white text-xs leading-snug">
                Learn Smarter <br />
                <span className="text-slate-300">with AI Evidence</span>
              </h4>
            </div>
          </div>

          <p className="text-[11px] text-slate-400 leading-relaxed relative z-10">
            Get answers backed by the actual lecture!
          </p>

          <div className="mt-3 h-1.5 w-full bg-gradient-to-r from-blue-500 via-indigo-500 to-purple-500 rounded-full opacity-60" />
        </div>
      </div>
    </aside>
  );
}

