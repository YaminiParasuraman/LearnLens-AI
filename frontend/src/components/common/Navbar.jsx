import React from 'react';
import { Video, Cpu } from 'lucide-react';
import ThemeToggle from './ThemeToggle';

export default function Navbar({ onNavigateHome, currentVideoTitle }) {
  return (
    <header className="bg-white border-b border-slate-200 sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <div 
          onClick={onNavigateHome}
          className="flex items-center gap-2 cursor-pointer select-none hover:opacity-80 transition"
        >
          <div className="bg-indigo-600 text-white p-2 rounded-lg">
            <Video className="w-5 h-5" />
          </div>
          <div>
            <span className="font-bold text-slate-800 text-lg">LearnLens AI</span>
            <span className="hidden sm:inline-block ml-2 text-xs bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full font-medium">
              Lightweight Cloud AI
            </span>
          </div>
        </div>

        {currentVideoTitle && (
          <div className="text-sm font-medium text-slate-600 truncate max-w-xs md:max-w-md">
            Now Studying: <span className="text-slate-900">{currentVideoTitle}</span>
          </div>
        )}

        <div className="flex items-center gap-3">
          <ThemeToggle />
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Cpu className="w-4 h-4 text-emerald-600" />
            <span className="hidden sm:inline">RAM Friendly &lt; 500MB</span>
          </div>
        </div>
      </div>
    </header>
  );
}

