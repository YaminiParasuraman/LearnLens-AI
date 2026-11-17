import React from 'react';

export default function LectureFrameMock({ className = 'w-full h-full' }) {
  return (
    <div className={`relative bg-[#0f172a] select-none overflow-hidden ${className}`}>
      {/* Background Room / Classroom Setting */}
      <div className="absolute inset-0 bg-gradient-to-r from-slate-900 via-slate-800 to-slate-900 opacity-90" />
      <div className="absolute top-0 right-0 w-3/4 h-full bg-[#18233b] border-l-4 border-slate-700/50 shadow-inner" />

      {/* Slide Projected onto the Screen */}
      <div className="absolute top-4 right-6 w-3/5 h-[85%] bg-white rounded-lg shadow-2xl p-4 flex flex-col justify-between overflow-hidden border border-slate-200">
        {/* Slide Header */}
        <div className="bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold text-center py-2 px-4 rounded-md shadow text-xs sm:text-sm tracking-wide">
          Neural Network Architecture
        </div>

        {/* Diagram: Input, Hidden, Output Layers */}
        <div className="flex-1 flex items-center justify-around px-2 py-3 relative">
          {/* Connection Lines (SVG) */}
          <svg className="absolute inset-0 w-full h-full pointer-events-none stroke-slate-300 stroke-[1.5]">
            {/* Input to Hidden lines */}
            <line x1="22%" y1="25%" x2="50%" y2="20%" />
            <line x1="22%" y1="25%" x2="50%" y2="35%" />
            <line x1="22%" y1="42%" x2="50%" y2="35%" />
            <line x1="22%" y1="42%" x2="50%" y2="50%" />
            <line x1="22%" y1="58%" x2="50%" y2="50%" />
            <line x1="22%" y1="58%" x2="50%" y2="65%" />
            <line x1="22%" y1="75%" x2="50%" y2="65%" />
            <line x1="22%" y1="75%" x2="50%" y2="80%" />
            {/* Hidden to Output lines */}
            <line x1="50%" y1="20%" x2="78%" y2="30%" />
            <line x1="50%" y1="35%" x2="78%" y2="30%" />
            <line x1="50%" y1="50%" x2="78%" y2="50%" />
            <line x1="50%" y1="65%" x2="78%" y2="70%" />
            <line x1="50%" y1="80%" x2="78%" y2="70%" />
          </svg>

          {/* Input Layer Column */}
          <div className="flex flex-col items-center z-10">
            <span className="text-[10px] font-bold text-slate-700 mb-2">Input<br />Layer</span>
            <div className="space-y-2">
              {[1, 2, 3, 4].map((i) => (
                <div key={i} className="w-5 h-5 sm:w-6 sm:h-6 rounded-full bg-blue-500 border-2 border-blue-600 shadow-sm" />
              ))}
            </div>
          </div>

          {/* Hidden Layer Column */}
          <div className="flex flex-col items-center z-10">
            <span className="text-[10px] font-bold text-slate-700 mb-2">Hidden<br />Layers</span>
            <div className="space-y-1.5">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="w-5 h-5 sm:w-6 sm:h-6 rounded-full bg-amber-400 border-2 border-amber-500 shadow-sm" />
              ))}
            </div>
          </div>

          {/* Output Layer Column */}
          <div className="flex flex-col items-center z-10">
            <span className="text-[10px] font-bold text-slate-700 mb-2">Output<br />Layer</span>
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <div key={i} className="w-5 h-5 sm:w-6 sm:h-6 rounded-full bg-emerald-500 border-2 border-emerald-600 shadow-sm" />
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Professor / Instructor Silhouette & Character Model */}
      <div className="absolute -bottom-2 left-6 z-20 flex flex-col items-center">
        {/* Head with glasses */}
        <div className="relative">
          <div className="w-14 h-16 bg-[#e0a97c] rounded-2xl shadow-md overflow-hidden relative">
            {/* Hair */}
            <div className="absolute top-0 inset-x-0 h-5 bg-[#1e293b] rounded-b-md" />
            {/* Glasses */}
            <div className="absolute top-6 left-2 right-2 flex justify-between">
              <div className="w-4 h-3 border-2 border-black rounded-sm bg-blue-100/30" />
              <div className="w-4 h-3 border-2 border-black rounded-sm bg-blue-100/30" />
            </div>
          </div>
        </div>

        {/* Torso in Black/Dark Polo */}
        <div className="w-24 h-24 bg-[#0f172a] rounded-t-3xl relative flex justify-center shadow-2xl">
          <div className="w-2 h-8 bg-slate-800" />
          {/* Extended arm pointing toward slide */}
          <div className="absolute -right-16 top-6 w-20 h-4 bg-[#0f172a] rotate-[-12deg] origin-left rounded-r-md flex items-center justify-end">
            {/* Hand pointing */}
            <div className="w-5 h-4 bg-[#e0a97c] rounded-r-full -mr-2" />
          </div>
        </div>
      </div>
    </div>
  );
}

