import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import { useAuth } from './AuthContext';
import { fetchUserPreferences, saveUserPreferences } from '../services/api';

const THEME_STORAGE_KEY = 'learnlens_theme';

export const getInitialTheme = () => {
  if (typeof window === 'undefined') return 'dark';
  const saved = localStorage.getItem(THEME_STORAGE_KEY);
  if (saved === 'dark' || saved === 'light' || saved === 'system') {
    return saved;
  }
  // Detect system theme on first visit if no theme is saved
  if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
    return 'dark';
  }
  if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) {
    return 'light';
  }
  return 'dark';
};

export const DEFAULT_PREFERENCES = {
  theme: 'dark',
  accentColor: 'indigo',
  fontSize: 'medium',
  density: 'comfortable',
  sidebarPreference: 'expanded',
  reduceAnimations: false,
  answerStyle: 'academic',
  answerLength: 'medium',
  language: 'automatic',
  responseFormat: 'paragraphs',
  learningMode: 'study',
  includeExamples: true,
  includeCodeExamples: false,
  explainTechnicalTerms: true,
  showTimestamps: true,
  showTranscriptEvidence: true,
  showVisualEvidence: true,
  transcriptPreference: 'hybrid',
  frameInterval: '10',
  ocrPreference: true,
  slideTextExtraction: true,
  diagramDetection: true,
  codeDetection: true,
  audioTranscription: true,
  autoLanguageDetection: true,
  enableNotifications: true,
  processingCompleted: true,
  processingFailed: true,
  notesGenerated: true,
  quizCompleted: true,
  aiTaskCompleted: true,
  aiTaskFailed: true,
  securityAlerts: true,
  inAppNotifications: true,
  emailNotifications: false,
  browserNotifications: false,
  processingCompletionAlerts: true,
  quizReminderAlerts: false,
  shareAnonymousAnalytics: false,
  showTranscript: true,
  showExtractedFrames: true,
  showOcrText: true,
  showProcessingDetails: true
};

const PreferencesContext = createContext({
  preferences: DEFAULT_PREFERENCES,
  theme: 'dark',
  isDark: true,
  toggleTheme: () => {},
  loading: false,
  saving: false,
  error: null,
  getSetting: (key) => DEFAULT_PREFERENCES[key],
  updateSetting: async () => {},
  updatePreferences: async () => {},
  resetSetting: async () => {},
  resetAllSettings: async () => {},
  refreshPreferences: async () => {}
});

export function PreferencesProvider({ children }) {
  const { user } = useAuth();
  const [preferences, setPreferences] = useState(() => {
    const initialTheme = getInitialTheme();
    return { ...DEFAULT_PREFERENCES, theme: initialTheme };
  });
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const applyTheme = useCallback((theme, accentColor) => {
    const root = document.documentElement;
    const prefersDark =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-color-scheme: dark)').matches;
    const isDark = theme === 'dark' || (theme === 'system' ? prefersDark : false);

    // Suppress CSS transitions temporarily so all elements switch colors together instantly
    root.classList.add('theme-transitioning');
    root.classList.toggle('dark', isDark);
    root.dataset.theme = isDark ? 'dark' : 'light';
    const supportedAccents = ['indigo', 'purple', 'blue', 'emerald'];
    root.dataset.accent = supportedAccents.includes(accentColor) ? accentColor : 'indigo';
    root.style.colorScheme = isDark ? 'dark' : 'light';

    // Force layout flush so new theme styles are applied immediately without transition
    void root.offsetHeight;

    // Release transition lock on the next frame so hover/click animations continue working normally
    if (typeof requestAnimationFrame !== 'undefined') {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          root.classList.remove('theme-transitioning');
        });
      });
    } else {
      root.classList.remove('theme-transitioning');
    }
  }, []);

  // Initialize theme on mount
  useEffect(() => {
    applyTheme(preferences.theme, preferences.accentColor);
  }, [applyTheme, preferences.theme, preferences.accentColor]);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.fontSize = preferences.fontSize || 'medium';
    root.dataset.density = preferences.density || 'comfortable';
    root.dataset.sidebarPreference = preferences.sidebarPreference || 'expanded';
    root.classList.toggle('reduce-motion', Boolean(preferences.reduceAnimations));
  }, [preferences.fontSize, preferences.density, preferences.sidebarPreference, preferences.reduceAnimations]);

  const refreshPreferences = useCallback(async () => {
    const initialTheme = getInitialTheme();
    if (!user?.id) {
      setPreferences((prev) => {
        const next = { ...DEFAULT_PREFERENCES, ...prev, theme: initialTheme };
        applyTheme(next.theme, next.accentColor);
        return next;
      });
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const pref = await fetchUserPreferences();
      if (pref && typeof pref === 'object') {
        const savedLocal = localStorage.getItem(THEME_STORAGE_KEY);
        const resolvedTheme = savedLocal || pref.theme || initialTheme;
        const merged = { ...DEFAULT_PREFERENCES, ...pref, theme: resolvedTheme };
        setPreferences(merged);
        applyTheme(merged.theme, merged.accentColor);
      }
    } catch (err) {
      setError(err.message || 'Failed to load preferences');
    } finally {
      setLoading(false);
    }
  }, [user?.id, applyTheme]);

  useEffect(() => {
    refreshPreferences();
  }, [refreshPreferences]);

  useEffect(() => {
    if (preferences.theme !== 'system' || typeof window === 'undefined' || !window.matchMedia) {
      return;
    }
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const handleChange = () => applyTheme('system', preferences.accentColor);
    mq.addEventListener('change', handleChange);
    return () => mq.removeEventListener('change', handleChange);
  }, [preferences.theme, preferences.accentColor, applyTheme]);

  const updatePreferences = useCallback(
    async (partialOrFull) => {
      const previous = preferences;
      const next = { ...preferences, ...partialOrFull };
      if (partialOrFull.theme) {
        try {
          localStorage.setItem(THEME_STORAGE_KEY, partialOrFull.theme);
        } catch {
          // ignore localStorage error
        }
      }
      setPreferences(next);
      applyTheme(next.theme, next.accentColor);
      setSaving(true);
      setError(null);
      try {
        if (user?.id) {
          await saveUserPreferences(next);
        }
        return next;
      } catch (err) {
        setPreferences(previous);
        applyTheme(previous.theme, previous.accentColor);
        setError(err.message || 'Failed to save preferences');
        throw err;
      } finally {
        setSaving(false);
      }
    },
    [preferences, applyTheme, user?.id]
  );

  const toggleTheme = useCallback(() => {
    const root = document.documentElement;
    const currentIsDark = root.dataset.theme !== 'light';
    const nextTheme = currentIsDark ? 'light' : 'dark';

    // 1. Immediately apply to DOM root & storage synchronously (instant visual update)
    try {
      localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch {
      // ignore
    }
    applyTheme(nextTheme, preferences.accentColor);

    // 2. Update React state
    setPreferences((prev) => ({ ...prev, theme: nextTheme }));

    // 3. Persist to backend asynchronously without blocking the UI
    if (user?.id) {
      saveUserPreferences({ ...preferences, theme: nextTheme }).catch(() => {});
    }
  }, [preferences, applyTheme, user?.id]);

  const updateSetting = useCallback(
    (key, value) => updatePreferences({ [key]: value }),
    [updatePreferences]
  );

  const resetSetting = useCallback(
    (key) => updatePreferences({ [key]: DEFAULT_PREFERENCES[key] }),
    [updatePreferences]
  );

  const resetAllSettings = useCallback(
    () => updatePreferences({ ...DEFAULT_PREFERENCES }),
    [updatePreferences]
  );

  const getSetting = useCallback(
    (key) => (key in preferences ? preferences[key] : DEFAULT_PREFERENCES[key]),
    [preferences]
  );

  const isDark = typeof document !== 'undefined'
    ? document.documentElement.dataset.theme !== 'light'
    : preferences.theme !== 'light';

  const value = useMemo(
    () => ({
      preferences,
      theme: preferences.theme,
      isDark,
      toggleTheme,
      loading,
      saving,
      error,
      getSetting,
      updateSetting,
      updatePreferences,
      resetSetting,
      resetAllSettings,
      refreshPreferences
    }),
    [
      preferences,
      isDark,
      toggleTheme,
      loading,
      saving,
      error,
      getSetting,
      updateSetting,
      updatePreferences,
      resetSetting,
      resetAllSettings,
      refreshPreferences
    ]
  );

  return (
    <PreferencesContext.Provider value={value}>
      {children}
    </PreferencesContext.Provider>
  );
}

export function usePreferences() {
  return useContext(PreferencesContext);
}
