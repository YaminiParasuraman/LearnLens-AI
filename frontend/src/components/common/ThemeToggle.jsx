import React from 'react';
import { Sun, Moon } from 'lucide-react';
import { usePreferences } from '../../contexts/PreferencesContext';

export default function ThemeToggle({ className = '', showLabel = false }) {
  const { preferences, toggleTheme } = usePreferences();
  
  // Check active theme state from dataset or preferences
  const isDark = typeof document !== 'undefined'
    ? document.documentElement.dataset.theme !== 'light'
    : preferences.theme !== 'light';

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isDark ? 'Switch to Light mode' : 'Switch to Dark mode'}
      title={isDark ? 'Switch to Light mode' : 'Switch to Dark mode'}
      className={`relative inline-flex items-center justify-center p-2 rounded-xl bg-[#F8FAFC] dark:bg-transparent hover:bg-[#EEF2FF] dark:hover:bg-slate-800/60 border border-[#CBD5E1] dark:border-slate-800/80 text-[#3730A3] dark:text-slate-400 dark:hover:text-white transition-all duration-200 cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#2563EB]/40 dark:focus:ring-indigo-500/50 group ${className}`}
    >
      <div className="relative w-5 h-5 flex items-center justify-center">
        {isDark ? (
          <Sun className="w-5 h-5 text-amber-400 transition-transform duration-300 transform rotate-0 hover:rotate-45" />
        ) : (
          <Moon className="w-5 h-5 text-[#3730A3] transition-transform duration-300 transform -rotate-12 hover:rotate-0" />
        )}
      </div>
      {showLabel && (
        <span className="ml-2 text-xs font-medium text-[#172033] dark:text-slate-300">
          {isDark ? 'Light Mode' : 'Dark Mode'}
        </span>
      )}
    </button>
  );
}
