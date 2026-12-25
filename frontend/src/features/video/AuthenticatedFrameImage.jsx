import React, { useState } from 'react';
import { AlertCircle, Film } from 'lucide-react';
import { useAuthenticatedMediaUrl } from '../../hooks/useAuthenticatedMediaUrl';

export default function AuthenticatedFrameImage({
  videoId,
  frameId,
  alt,
  containerClassName = 'relative aspect-video w-full overflow-hidden bg-slate-950',
  imageClassName = 'h-full w-full object-contain',
  loading = 'lazy',
}) {
  const { url, error, loading: tokenLoading } = useAuthenticatedMediaUrl(videoId, frameId);
  const [loadedUrl, setLoadedUrl] = useState(null);
  const [failedUrl, setFailedUrl] = useState(null);
  const imageFailed = Boolean(error) || (url && failedUrl === url);
  const imageLoaded = url && loadedUrl === url;

  return (
    <div className={containerClassName}>
      {imageFailed ? (
        <div
          role="img"
          aria-label="Frame image unavailable"
          className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-900/90 px-3 text-center text-slate-400"
        >
          <AlertCircle className="h-5 w-5 text-amber-400" />
          <span className="text-[11px]">
            {error?.message || 'Frame image could not be loaded.'}
          </span>
        </div>
      ) : (
        <>
          {!imageLoaded && (
            <div
              role="status"
              aria-live="polite"
              className="absolute inset-0 flex items-center justify-center bg-slate-900/80 animate-pulse"
            >
              <Film className="h-5 w-5 text-slate-700" />
              {tokenLoading && <span className="sr-only">Authorizing frame image</span>}
            </div>
          )}
          {url && (
            <img
              src={url}
              alt={alt}
              loading={loading}
              onLoad={() => setLoadedUrl(url)}
              onError={() => setFailedUrl(url)}
              className={`${imageClassName} ${imageLoaded ? 'opacity-100' : 'opacity-0'}`}
            />
          )}
        </>
      )}
    </div>
  );
}
