import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, PlayCircle } from 'lucide-react';
import { formatTimestamp } from '../../utils/formatters';
import { useAuthenticatedMediaUrl } from '../../hooks/useAuthenticatedMediaUrl';

export default function VideoPlayer({ video, onTimeUpdate }) {
  const videoRef = useRef(null);
  const [playbackError, setPlaybackError] = useState(false);
  const {
    url: streamUrl,
    error: streamError,
    loading: streamLoading,
  } = useAuthenticatedMediaUrl(video?.id);

  useEffect(() => {
    setPlaybackError(false);
  }, [video?.id]);

  const seekTo = (seconds) => {
    if (videoRef.current) {
      videoRef.current.currentTime = seconds;
      videoRef.current.play();
    }
  };

  return (
    <div className="bg-[#121827] rounded-xl overflow-hidden shadow-lg border border-slate-800">
      <div className="aspect-video w-full bg-black relative flex items-center justify-center">
        {video && (streamError || playbackError) ? (
          <div role="alert" className="flex flex-col items-center gap-2 px-4 text-center text-slate-400">
            <AlertCircle className="h-8 w-8 text-amber-400" />
            <p className="text-sm">{streamError?.message || 'Video playback failed to load.'}</p>
          </div>
        ) : video && streamLoading ? (
          <div role="status" aria-live="polite" className="flex flex-col items-center gap-2 text-slate-400">
            <PlayCircle className="h-8 w-8 animate-pulse" />
            <p className="text-sm">Preparing secure video playback…</p>
          </div>
        ) : video && streamUrl ? (
          <video
            ref={videoRef}
            controls
            className="w-full h-full object-contain"
            onTimeUpdate={(e) => onTimeUpdate && onTimeUpdate(e.target.currentTime)}
            src={streamUrl || undefined}
            onError={() => setPlaybackError(true)}
          >
            Your browser does not support video playback.
          </video>
        ) : (
          <div className="text-center text-slate-500">
            <PlayCircle className="w-12 h-12 mx-auto mb-2 opacity-50" />
            <p>No video selected</p>
          </div>
        )}
      </div>

      {video && (
        <div className="p-4 bg-[#0d121f] text-white flex justify-between items-center text-sm border-t border-slate-800">
          <div>
            <h3 className="font-semibold text-slate-100">{video.title}</h3>
            <p className="text-xs text-slate-400">Duration: {formatTimestamp(video.duration)}</p>
          </div>
        </div>
      )}
    </div>
  );
}

