import React from 'react';
import { Home, Library, Sparkles, FileText, User } from 'lucide-react';

const mobileNavItems = [
  { id: 'dashboard', label: 'Home', icon: Home },
  { id: 'library', label: 'Library', icon: Library },
  { id: 'assistant', label: 'AI', icon: Sparkles },
  { id: 'notes', label: 'Notes', icon: FileText },
  { id: 'settings', label: 'Profile', icon: User },
];

export default function MobileBottomNav({ activeTab, onSelectTab }) {
  return (
    <nav
      aria-label="Mobile Navigation"
      className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 dark:bg-[#0d121f]/95 backdrop-blur-md border-t border-[#E2E8F0] dark:border-slate-800/90 pb-safe"
    >
      <div className="grid grid-cols-5 h-16 max-w-md mx-auto px-1">
        {mobileNavItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              aria-current={isActive ? 'page' : undefined}
              onClick={() => onSelectTab(item.id)}
              className={`relative flex flex-col items-center justify-center gap-1 min-h-[44px] rounded-xl transition-colors duration-150 cursor-pointer ${
                isActive
                  ? 'text-[#2563EB] dark:text-indigo-400'
                  : 'text-[#475569] dark:text-slate-400 hover:text-[#172033] dark:hover:text-slate-200 active:text-[#172033] dark:active:text-white'
              }`}
            >
              {isActive && (
                <span className="absolute top-1 w-6 h-0.5 rounded-full bg-[#2563EB] dark:bg-indigo-400" />
              )}
              <div
                className={`p-1 rounded-lg transition-colors duration-150 ${
                  isActive
                    ? 'bg-[#EEF2FF] dark:bg-indigo-500/20'
                    : item.id === 'assistant'
                    ? 'bg-[#EEF2FF]/70 dark:bg-indigo-500/10 text-[#3730A3] dark:text-indigo-300'
                    : ''
                }`}
              >
                <Icon className={`w-5 h-5 ${isActive ? 'stroke-[2.25]' : 'stroke-[1.75]'}`} />
              </div>
              <span className="text-[11px] font-medium leading-none">{item.label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
