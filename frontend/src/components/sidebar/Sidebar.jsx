import React, { useState } from 'react';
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
  LogOut,
  ChevronLeft,
  ChevronRight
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

export default function Sidebar({ activeTab = 'dashboard', onSelectTab, onClose }) {
  const { user, logout } = useAuth();
  const [collapsed, setCollapsed] = useState(false);

  const initials = user?.full_name
    ? user.full_name
        .split(' ')
        .map((w) => w[0])
        .join('')
        .toUpperCase()
        .slice(0, 2)
    : 'U';

  return (
    <aside
      className={`${
        collapsed ? 'w-20' : 'w-64'
      } bg-white dark:bg-[#0d121f] border-r border-[#E2E8F0] dark:border-slate-800/80 flex flex-col justify-between h-full overflow-y-auto p-3.5 text-[#475569] dark:text-slate-300 select-none transition-all duration-200`}
    >
      <div>
        {/* Brand / Logo + Collapse Toggle */}
        <div className={`flex items-center ${collapsed ? 'justify-center' : 'justify-between'} px-1.5 py-2.5 mb-5`}>
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-[#2563EB] to-[#7C3AED] dark:from-blue-600 dark:to-indigo-500 flex items-center justify-center text-white shadow-md shadow-indigo-500/20 shrink-0">
              <GraduationCap className="w-6 h-6" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <h1 className="font-bold text-[#172033] dark:text-white text-base leading-tight tracking-wide truncate">LearnLens AI</h1>
                <p className="text-xs text-[#64748B] dark:text-slate-400 font-medium truncate">AI Learning Assistant</p>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden lg:flex p-1.5 rounded-lg text-[#64748B] dark:text-slate-400 hover:text-[#172033] dark:hover:text-white hover:bg-[#F1F5F9] dark:hover:bg-slate-800/60 transition cursor-pointer shrink-0"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Navigation List */}
        <nav className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = item.id === activeTab;
            return (
              <button
                key={item.id}
                type="button"
                title={collapsed ? item.label : undefined}
                aria-current={isActive ? 'page' : undefined}
                onClick={() => onSelectTab && onSelectTab(item.id)}
                className={`group w-full flex items-center ${
                  collapsed ? 'justify-center px-2' : 'gap-3.5 px-3.5'
                } py-2.5 rounded-xl text-sm font-medium transition-all duration-150 cursor-pointer ${
                  isActive
                    ? 'bg-gradient-to-r from-[#2563EB] to-[#7C3AED] dark:from-blue-600 dark:via-indigo-600 dark:to-purple-600 text-white shadow-md shadow-blue-600/20 dark:shadow-lg dark:shadow-indigo-600/25'
                    : 'text-[#475569] dark:text-slate-400 hover:text-[#172033] dark:hover:text-slate-200 hover:bg-[#F1F5F9] dark:hover:bg-slate-800/60'
                }`}
              >
                <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-white' : 'text-[#64748B] dark:text-slate-400 group-hover:text-[#172033] dark:group-hover:text-slate-200'}`} />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 pt-4">
        {/* User Card with Quick Profile & Logout */}
        <div
          className={`p-2.5 rounded-2xl bg-white dark:bg-[#121829] border border-[#E2E8F0] dark:border-slate-800/90 shadow-sm dark:shadow-none flex items-center ${
            collapsed ? 'flex-col gap-2' : 'justify-between gap-2'
          }`}
        >
          <button
            type="button"
            onClick={() => onSelectTab && onSelectTab('settings')}
            title={user?.full_name || 'Settings'}
            className="flex items-center gap-2.5 min-w-0 text-left cursor-pointer hover:opacity-85 transition"
          >
            <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-[#7C3AED] to-[#2563EB] dark:from-purple-600 dark:to-indigo-600 flex items-center justify-center text-white font-bold text-xs shrink-0 shadow-md shadow-purple-600/20 dark:shadow-purple-600/30">
              {initials}
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="text-xs font-semibold text-[#172033] dark:text-white truncate leading-tight">
                  {user?.full_name || 'Student'}
                </p>
                <p className="text-[10px] text-[#64748B] dark:text-slate-400 truncate leading-tight">
                  {user?.email || 'Settings'}
                </p>
              </div>
            )}
          </button>

          <button
            type="button"
            onClick={logout}
            title="Log Out"
            className="p-1.5 rounded-lg text-[#64748B] dark:text-slate-400 hover:text-[#DC2626] dark:hover:text-red-400 hover:bg-[#FEF2F2] dark:hover:bg-red-500/10 transition cursor-pointer shrink-0"
            aria-label="Log Out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>

        {/* Bottom Promo Card (hidden when collapsed) */}
        {!collapsed && (
          <div className="relative rounded-2xl p-4 overflow-hidden border border-[#E2E8F0] dark:border-indigo-900/40 bg-[#F8FAFC] dark:bg-gradient-to-b dark:from-[#161c33] dark:to-[#12162b] shadow-sm dark:shadow-lg">
            <div className="absolute -right-6 -bottom-6 w-28 h-28 bg-indigo-500/10 dark:bg-indigo-600/20 rounded-full blur-2xl pointer-events-none" />

            <div className="flex items-start gap-3 relative z-10 mb-2">
              <div className="w-8 h-8 rounded-xl bg-amber-100 dark:bg-amber-500/20 border border-amber-200 dark:border-amber-500/30 flex items-center justify-center shrink-0 text-amber-600 dark:text-amber-400 shadow-sm">
                <Lightbulb className="w-4 h-4" />
              </div>
              <div>
                <h4 className="font-semibold text-[#172033] dark:text-white text-xs leading-snug">
                  Learn Smarter <br />
                  <span className="text-[#475569] dark:text-slate-300">with AI Evidence</span>
                </h4>
              </div>
            </div>

            <p className="text-[11px] text-[#475569] dark:text-slate-400 leading-relaxed relative z-10">
              Get answers backed by the actual lecture!
            </p>

            <div className="mt-3 h-1.5 w-full bg-[#E2E8F0] dark:bg-slate-800 rounded-full overflow-hidden">
              <div className="h-full w-full bg-gradient-to-r from-[#2563EB] to-[#7C3AED] dark:from-blue-500 dark:via-indigo-500 dark:to-purple-500 rounded-full opacity-90 dark:opacity-60" />
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

