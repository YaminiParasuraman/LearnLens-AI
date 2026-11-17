import React, { useRef } from 'react';
import VideoPlayer from '../components/video/VideoPlayer';
import ChatBox from '../components/chat/ChatBox';
import { ArrowLeft } from 'lucide-react';

export default function WorkspacePage({ video, onBack }) {
  const playerRef = useRef(null);

  const handleSeek = (timestamp) => {
    // In full implementation, forward timestamp to VideoPlayer ref
    console.log(`Seeking video to timestamp: ${timestamp}s`);
  };

  return (
    <div className="max-w-7xl mx-auto py-6 px-4">
      {/* Back Button */}
      <button
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 mb-6 transition"
      >
        <ArrowLeft className="w-4 h-4" />
        <span>Back to Video Library</span>
      </button>

      {/* Grid: Left = Video Player, Right = RAG Chat */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7">
          <VideoPlayer video={video} />
        </div>
        <div className="lg:col-span-5">
          <ChatBox videoId={video.id} onSeekTimestamp={handleSeek} />
        </div>
      </div>
    </div>
  );
}

