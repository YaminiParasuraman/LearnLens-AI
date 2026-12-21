import { useEffect, useState } from 'react';
import { getFrameImageUrl, getVideoStreamUrl } from '../services/api';

export function useAuthenticatedMediaUrl(videoId, frameId = null, retryKey = 0) {
  const mediaKey = videoId == null
    ? ''
    : `${videoId}:${frameId == null ? 'stream' : `frame:${frameId}`}:${retryKey}`;
  const [mediaState, setMediaState] = useState({
    key: '',
    url: null,
    error: null,
    loading: false,
  });

  useEffect(() => {
    let cancelled = false;
    if (!mediaKey) {
      setMediaState({ key: mediaKey, url: null, error: null, loading: false });
      return () => {
        cancelled = true;
      };
    }

    setMediaState({ key: mediaKey, url: null, error: null, loading: true });
    const request = frameId == null
      ? getVideoStreamUrl(videoId)
      : getFrameImageUrl(videoId, frameId);

    request.then((url) => {
      if (!cancelled) {
        setMediaState({ key: mediaKey, url, error: null, loading: false });
      }
    }).catch((error) => {
      if (!cancelled) {
        setMediaState({
          key: mediaKey,
          url: null,
          error,
          loading: false,
        });
      }
    });

    return () => {
      cancelled = true;
    };
  }, [mediaKey, videoId, frameId]);

  if (mediaState.key !== mediaKey) {
    return { url: null, error: null, loading: Boolean(mediaKey) };
  }
  return {
    url: mediaState.url,
    error: mediaState.error,
    loading: mediaState.loading,
  };
}
