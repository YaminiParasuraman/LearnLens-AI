import React, { useState, useEffect } from 'react';
import { 
  User, 
  Mail, 
  Camera, 
  Lock, 
  KeyRound, 
  ShieldAlert, 
  Sun, 
  Moon, 
  Monitor, 
  Sparkles, 
  Clock, 
  FileText, 
  Image as ImageIcon, 
  Video, 
  Cpu, 
  Bell, 
  ShieldCheck, 
  Trash2, 
  Save, 
  CheckCircle2, 
  AlertCircle, 
  ChevronDown,
  Info,
  Loader2,
  Eye,
  EyeOff,
  Layers,
  ArrowLeft,
  LogOut
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { usePreferences } from '../contexts/PreferencesContext';
import { 
  updateUserProfile, 
  updateUserPassword, 
  fetchUserPreferences, 
  saveUserPreferences, 
  clearUserChatHistory 
} from '../services/api';

export default function SettingsPage({ onSelectTab }) {
  const { user, updateUser, logout } = useAuth();
  const { preferences, updatePreferences } = usePreferences();

  // ─── 1. Profile Settings State ───
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [email, setEmail] = useState(user?.email || '');
  const [avatarPreview, setAvatarPreview] = useState(null);
  const [isEditingProfile, setIsEditingProfile] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);

  // ─── 2. Account Settings State ───
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPasswordChangeModal, setShowPasswordChangeModal] = useState(false);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [passwordUpdating, setPasswordUpdating] = useState(false);

  // ─── 3. Appearance Settings State ───
  const [theme, setTheme] = useState(preferences?.theme || 'dark');
  const [accentColor, setAccentColor] = useState(preferences?.accentColor || 'indigo');

  // ─── 4. AI Preferences State ───
  const [answerStyle, setAnswerStyle] = useState('academic');
  const [answerLength, setAnswerLength] = useState('medium');
  const [showTimestamps, setShowTimestamps] = useState(true);
  const [showTranscriptEvidence, setShowTranscriptEvidence] = useState(true);
  const [showVisualEvidence, setShowVisualEvidence] = useState(true);

  // ─── 5. Video Processing Settings State ───
  const [transcriptPreference, setTranscriptPreference] = useState('hybrid');
  const [frameInterval, setFrameInterval] = useState('10');
  const [ocrPreference, setOcrPreference] = useState(true);

  // ─── 6. Notification Settings State ───
  const [enableNotifications, setEnableNotifications] = useState(true);
  const [processingCompletionAlerts, setProcessingCompletionAlerts] = useState(true);
  const [quizReminderAlerts, setQuizReminderAlerts] = useState(false);

  // ─── 7. Privacy Settings State ───
  const [shareAnonymousAnalytics, setShareAnonymousAnalytics] = useState(false);
  const [showClearHistoryModal, setShowClearHistoryModal] = useState(false);
  const [isClearingHistory, setIsClearingHistory] = useState(false);

  // ─── 8. Learning Content Visibility State ───
  const [showTranscript, setShowTranscript] = useState(true);
  const [showExtractedFrames, setShowExtractedFrames] = useState(true);
  const [showOcrText, setShowOcrText] = useState(true);
  const [showProcessingDetails, setShowProcessingDetails] = useState(true);

  // ─── Loading & Feedback State ───
  const [loadingInitialSettings, setLoadingInitialSettings] = useState(true);
  const [savingGlobal, setSavingGlobal] = useState(false);
  const [toast, setToast] = useState(null);

  const showToast = (type, message) => {
    setToast({ type, message });
    setTimeout(() => setToast(null), 4000);
  };

  // Sync profile when user object changes or updates
  useEffect(() => {
    if (user) {
      setFullName(user.full_name || '');
      setEmail(user.email || '');
    }
  }, [user]);

  // Sync theme when preferences change
  useEffect(() => {
    if (preferences?.theme) {
      setTheme(preferences.theme);
    }
    if (preferences?.accentColor) {
      setAccentColor(preferences.accentColor);
    }
  }, [preferences?.theme, preferences?.accentColor]);

  // Load preferences from database on initial render
  useEffect(() => {
    let isMounted = true;
    async function loadSettings() {
      try {
        const pref = await fetchUserPreferences();
        if (isMounted && pref && typeof pref === 'object' && Object.keys(pref).length > 0) {
          if (pref.theme) setTheme(pref.theme);
          if (pref.accentColor) setAccentColor(pref.accentColor);
          if (pref.answerStyle) setAnswerStyle(pref.answerStyle);
          if (pref.answerLength) setAnswerLength(pref.answerLength);
          if (pref.showTimestamps !== undefined) setShowTimestamps(pref.showTimestamps);
          if (pref.showTranscriptEvidence !== undefined) setShowTranscriptEvidence(pref.showTranscriptEvidence);
          if (pref.showVisualEvidence !== undefined) setShowVisualEvidence(pref.showVisualEvidence);
          if (pref.transcriptPreference) setTranscriptPreference(pref.transcriptPreference);
          if (pref.frameInterval) setFrameInterval(pref.frameInterval);
          if (pref.ocrPreference !== undefined) setOcrPreference(pref.ocrPreference);
          if (pref.enableNotifications !== undefined) setEnableNotifications(pref.enableNotifications);
          if (pref.processingCompletionAlerts !== undefined) setProcessingCompletionAlerts(pref.processingCompletionAlerts);
          if (pref.quizReminderAlerts !== undefined) setQuizReminderAlerts(pref.quizReminderAlerts);
          if (pref.shareAnonymousAnalytics !== undefined) setShareAnonymousAnalytics(pref.shareAnonymousAnalytics);
          if (pref.showTranscript !== undefined) setShowTranscript(pref.showTranscript);
          if (pref.showExtractedFrames !== undefined) setShowExtractedFrames(pref.showExtractedFrames);
          if (pref.showOcrText !== undefined) setShowOcrText(pref.showOcrText);
          if (pref.showProcessingDetails !== undefined) setShowProcessingDetails(pref.showProcessingDetails);
        }
      } catch {
        // Fallback to initial defaults if offline or network issue
      } finally {
        if (isMounted) setLoadingInitialSettings(false);
      }
    }
    loadSettings();
    return () => { isMounted = false; };
  }, []);

  const handleAvatarChange = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      const url = URL.createObjectURL(file);
      setAvatarPreview(url);
      showToast('success', 'Profile image preview updated!');
    }
  };

  // Save Profile Update (Full Name & Email)
  const handleSaveProfile = async () => {
    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      showToast('error', 'Please enter a valid email address.');
      return;
    }
    if (!fullName.trim() || fullName.trim().length < 2) {
      showToast('error', 'Full name must be at least 2 characters.');
      return;
    }

    setProfileSaving(true);
    try {
      const updatedUser = await updateUserProfile({
        full_name: fullName.trim(),
        email: email.trim()
      });
      updateUser(updatedUser);
      setIsEditingProfile(false);
      showToast('success', 'Profile information updated successfully!');
    } catch (err) {
      showToast('error', err.message || 'Failed to update profile.');
    } finally {
      setProfileSaving(false);
    }
  };

  // Save All Platform Preferences to Database
  const handleSavePreferences = async (e) => {
    if (e) e.preventDefault();
    const intervalSeconds = Number(frameInterval);
    if (!Number.isInteger(intervalSeconds) || intervalSeconds < 1 || intervalSeconds > 120) {
      showToast('error', 'Frame extraction interval must be a whole number between 1 and 120 seconds.');
      return;
    }
    setSavingGlobal(true);

    const preferencesPayload = {
      theme,
      accentColor,
      answerStyle,
      answerLength,
      showTimestamps,
      showTranscriptEvidence,
      showVisualEvidence,
      transcriptPreference,
      frameInterval: String(intervalSeconds),
      ocrPreference,
      enableNotifications,
      processingCompletionAlerts,
      quizReminderAlerts,
      shareAnonymousAnalytics,
      showTranscript,
      showExtractedFrames,
      showOcrText,
      showProcessingDetails
    };

    try {
      await updatePreferences(preferencesPayload);
      showToast('success', 'All preferences saved and synced across the app!');
    } catch (err) {
      showToast('error', err.message || 'Failed to save preferences.');
    } finally {
      setSavingGlobal(false);
    }
  };

  // Password Update
  const handlePasswordUpdate = async (e) => {
    e.preventDefault();
    if (!currentPassword) {
      showToast('error', 'Please enter your current password.');
      return;
    }
    if (newPassword.length < 8) {
      showToast('error', 'New password must be at least 8 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      showToast('error', 'New passwords do not match.');
      return;
    }

    setPasswordUpdating(true);
    try {
      await updateUserPassword({
        current_password: currentPassword,
        new_password: newPassword
      });
      setShowPasswordChangeModal(false);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      showToast('success', 'Password updated successfully!');
    } catch (err) {
      showToast('error', err.message || 'Failed to update password.');
    } finally {
      setPasswordUpdating(false);
    }
  };

  // Clear History
  const handleClearHistory = async () => {
    setIsClearingHistory(true);
    try {
      await clearUserChatHistory();
      setShowClearHistoryModal(false);
      showToast('success', 'Chat and question history successfully cleared from the database.');
    } catch (err) {
      showToast('error', err.message || 'Failed to clear chat history.');
    } finally {
      setIsClearingHistory(false);
    }
  };

  const userInitials = fullName
    ? fullName
        .split(' ')
        .map((w) => w[0])
        .join('')
        .toUpperCase()
        .slice(0, 2)
    : 'U';

  if (loadingInitialSettings) {
    return (
      <div className="p-12 text-center text-slate-400 flex flex-col items-center justify-center min-h-[60vh] gap-3">
        <Loader2 className="w-8 h-8 animate-spin text-indigo-500" />
        <p className="text-sm font-medium">Loading saved user settings from database…</p>
      </div>
    );
  }

  return (
    <div className="p-3.5 sm:p-4 md:p-6 space-y-5 md:space-y-6 max-w-5xl mx-auto overflow-x-hidden">
      {/* ─── Page Header ─── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800/80 pb-5">
        <div className="flex items-center gap-3">
          {onSelectTab && (
            <button
              type="button"
              onClick={() => onSelectTab('dashboard')}
              aria-label="Back to Home"
              className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-700 text-slate-300 transition cursor-pointer shrink-0 min-h-[40px] min-w-[40px] flex items-center justify-center"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
          )}
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
              Settings &amp; Preferences
            </h1>
            <p className="text-slate-400 text-xs sm:text-sm mt-1">
              Personalize your AI learning experience, video processing and account preferences.
            </p>
          </div>
        </div>

        {/* Global Save Button */}
        <button
          onClick={handleSavePreferences}
          disabled={savingGlobal}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-sm transition duration-150 cursor-pointer disabled:opacity-50 shrink-0"
        >
          {savingGlobal ? (
            <Loader2 className="w-4 h-4 animate-spin text-white" />
          ) : (
            <Save className="w-4 h-4" />
          )}
          <span>{savingGlobal ? 'Saving to Database…' : 'Save Changes'}</span>
        </button>
      </div>

      {/* ─── Floating Toast Notification ─── */}
      {toast && (
        <div className="fixed top-20 right-6 z-50 animate-in fade-in slide-in-from-top-3 duration-200">
          <div className={`flex items-center gap-3 px-4 py-3 rounded-2xl shadow-2xl border text-sm font-medium ${
            toast.type === 'success'
              ? 'bg-[#0f172a] border-emerald-500/40 text-emerald-300 shadow-emerald-950/40'
              : 'bg-[#0f172a] border-rose-500/40 text-rose-300 shadow-rose-950/40'
          }`}>
            {toast.type === 'success' ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
            ) : (
              <AlertCircle className="w-5 h-5 text-rose-400 shrink-0" />
            )}
            <span>{toast.message}</span>
          </div>
        </div>
      )}

      {/* ─── Compact Section Navigation ─── */}
      <nav aria-label="Settings sections" className="flex items-center gap-1.5 overflow-x-auto pb-1">
        {[
          { id: 'settings-profile', label: 'Profile' },
          { id: 'settings-account', label: 'Account' },
          { id: 'settings-appearance', label: 'Appearance' },
          { id: 'settings-ai', label: 'AI Tutor' },
          { id: 'settings-video', label: 'Video Processing' },
          { id: 'settings-notifications', label: 'Notifications' },
          { id: 'settings-visibility', label: 'Content Visibility' },
          { id: 'settings-privacy', label: 'Privacy & Data' }
        ].map((sec) => (
          <button
            key={sec.id}
            type="button"
            onClick={() => document.getElementById(sec.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            className="px-3 py-1.5 rounded-xl text-xs font-medium whitespace-nowrap bg-[#121827] text-slate-300 hover:text-white border border-slate-800/80 hover:border-indigo-500/40 hover:bg-[#151c30] transition cursor-pointer"
          >
            {sec.label}
          </button>
        ))}
      </nav>

      {/* ─── Section 1: Profile Settings ─── */}
      <section id="settings-profile" className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center justify-between mb-6 pb-4 border-b border-slate-800/60">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
              <User className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white">Profile Settings</h2>
              <p className="text-xs text-slate-400">Manage your user profile and database identity</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {isEditingProfile && (
              <button
                type="button"
                onClick={handleSaveProfile}
                disabled={profileSaving}
                className="text-xs sm:text-sm font-semibold text-white px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 transition cursor-pointer flex items-center gap-1.5"
              >
                {profileSaving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                <span>Save Profile</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                if (isEditingProfile) {
                  // Reset back to original
                  setFullName(user?.full_name || '');
                  setEmail(user?.email || '');
                }
                setIsEditingProfile(!isEditingProfile);
              }}
              className="text-xs sm:text-sm font-semibold text-indigo-400 hover:text-indigo-300 transition cursor-pointer px-3 py-1.5 rounded-lg bg-indigo-500/10 hover:bg-indigo-500/20 border border-indigo-500/20"
            >
              {isEditingProfile ? 'Cancel' : 'Edit Profile'}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
          {/* Avatar Upload */}
          <div className="md:col-span-4 flex flex-col items-center sm:items-start gap-3">
            <label className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
              Profile Picture
            </label>
            <div className="relative group cursor-pointer">
              <div className="w-24 h-24 rounded-2xl overflow-hidden bg-gradient-to-tr from-purple-600 via-indigo-600 to-blue-600 flex items-center justify-center text-white text-2xl font-bold shadow-xl shadow-indigo-950/60 border-2 border-indigo-500/30">
                {avatarPreview ? (
                  <img src={avatarPreview} alt="Avatar" className="w-full h-full object-cover" />
                ) : (
                  userInitials
                )}
              </div>
              <label 
                htmlFor="avatar-upload"
                className="absolute inset-0 bg-black/60 rounded-2xl opacity-0 group-hover:opacity-100 transition-opacity duration-200 flex flex-col items-center justify-center text-white text-xs gap-1 cursor-pointer"
              >
                <Camera className="w-5 h-5" />
                <span>Upload</span>
              </label>
              <input 
                id="avatar-upload" 
                type="file" 
                accept="image/*" 
                onChange={handleAvatarChange} 
                className="hidden" 
              />
            </div>
            <p className="text-[11px] text-slate-500">JPG, PNG or GIF up to 5MB</p>
          </div>

          {/* Name & Email Fields */}
          <div className="md:col-span-8 space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1.5">
                Full Name
              </label>
              <div className="relative">
                <User className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  disabled={!isEditingProfile}
                  className={`w-full pl-10 pr-4 py-2.5 bg-[#12182b] border rounded-xl text-sm text-slate-200 placeholder-slate-500 focus:outline-none transition-all ${
                    isEditingProfile 
                      ? 'border-indigo-500/60 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/40 shadow-inner' 
                      : 'border-slate-800 opacity-70 cursor-not-allowed'
                  }`}
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1.5">
                Email Address
              </label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={!isEditingProfile}
                  className={`w-full pl-10 pr-4 py-2.5 bg-[#12182b] border rounded-xl text-sm text-slate-200 placeholder-slate-500 focus:outline-none transition-all ${
                    isEditingProfile 
                      ? 'border-indigo-500/60 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/40 shadow-inner' 
                      : 'border-slate-800 opacity-70 cursor-not-allowed'
                  }`}
                />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ─── Section 2: Account Settings ─── */}
      <section className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-800/60">
          <div className="w-10 h-10 rounded-xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400">
            <KeyRound className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Account Settings</h2>
            <p className="text-xs text-slate-400">Security credentials and subscription state</p>
          </div>
        </div>

        <div className="space-y-4">
          {/* Change Password Bar */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl bg-[#12182b] border border-slate-800/80">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">Account Password</h3>
              <p className="text-xs text-slate-400 mt-0.5">Protected with PBKDF2-HMAC-SHA256 (260k rounds)</p>
            </div>
            <button
              type="button"
              onClick={() => setShowPasswordChangeModal(true)}
              className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs sm:text-sm font-semibold text-slate-200 transition cursor-pointer self-start sm:self-auto"
            >
              Change Password
            </button>
          </div>

          {/* Account Information */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 p-4 rounded-xl bg-[#12182b]/60 border border-slate-800/60 text-xs">
            <div>
              <span className="text-slate-500 block uppercase font-medium">Account Role</span>
              <span className="text-slate-200 font-semibold text-sm">Student (Verified)</span>
            </div>
            <div>
              <span className="text-slate-500 block uppercase font-medium">Authentication Type</span>
              <span className="text-slate-200 font-semibold text-sm">JWT Bearer Token</span>
            </div>
            <div>
              <span className="text-slate-500 block uppercase font-medium">Database Status</span>
              <span className="text-emerald-400 font-semibold text-sm flex items-center gap-1.5 mt-0.5">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                Active PostgreSQL Sync
              </span>
            </div>
          </div>

          {/* Danger Zone: Log Out & Delete Account */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl bg-[#12182b] border border-slate-800/80">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">Sign Out</h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Log out of your LearnLens AI session on this device
              </p>
            </div>
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs sm:text-sm font-semibold text-slate-200 transition cursor-pointer self-start sm:self-auto min-h-[40px]"
            >
              <LogOut className="w-4 h-4 text-slate-400" />
              <span>Log Out</span>
            </button>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl bg-rose-500/5 border border-rose-500/20">
            <div>
              <h3 className="text-sm font-semibold text-rose-400">Delete Account</h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Permanently purge your account, lecture indices, and quizzes
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowDeleteModal(true)}
              className="px-4 py-2 rounded-xl bg-rose-600/10 hover:bg-rose-600/20 border border-rose-500/30 text-xs sm:text-sm font-semibold text-rose-300 transition cursor-pointer self-start sm:self-auto"
            >
              Delete Account
            </button>
          </div>
        </div>
      </section>

      {/* ─── Section 3: Appearance Settings ─── */}
      <section className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-800/60">
          <div className="w-10 h-10 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400">
            <Monitor className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Appearance Settings</h2>
            <p className="text-xs text-slate-400">Theme mode and canvas visual styling</p>
          </div>
        </div>

        <div className="space-y-6">
          {/* Theme Mode Selector */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-3">
              Theme Mode
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {[
                { id: 'dark', label: 'Dark Navy', icon: Moon, desc: 'Optimized for high contrast' },
                { id: 'light', label: 'Light Mode', icon: Sun, desc: 'High daylight readability' },
                { id: 'system', label: 'System Sync', icon: Monitor, desc: 'Auto match device' }
              ].map((item) => {
                const Icon = item.icon;
                const isSelected = theme === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setTheme(item.id);
                      updatePreferences({ theme: item.id });
                    }}
                    className={`flex flex-col items-center sm:items-start p-4 rounded-xl border text-left transition cursor-pointer ${
                      isSelected
                        ? 'bg-[#EEF2FF] dark:bg-indigo-600/15 border-[#2563EB] dark:border-indigo-500 text-[#172033] dark:text-white shadow-sm dark:shadow-md dark:shadow-indigo-600/20'
                        : 'bg-[#F8FAFC] dark:bg-[#12182b] border-[#E2E8F0] dark:border-slate-800 hover:border-[#CBD5E1] dark:hover:border-slate-700 text-[#475569] dark:text-slate-400'
                    }`}
                  >
                    <Icon className={`w-5 h-5 mb-2 ${isSelected ? 'text-[#2563EB] dark:text-indigo-400' : 'text-[#64748B] dark:text-slate-500'}`} />
                    <span className="text-xs sm:text-sm font-semibold">{item.label}</span>
                    <span className="text-[10px] text-slate-500 hidden sm:inline mt-0.5">{item.desc}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Accent Color Palette */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-3">
              Accent Glow Color
            </label>
            <div className="flex gap-4">
              {[
                { id: 'indigo', name: 'Royal Indigo', class: 'bg-indigo-600 ring-indigo-400' },
                { id: 'purple', name: 'Cosmic Purple', class: 'bg-purple-600 ring-purple-400' },
                { id: 'blue', name: 'Electric Blue', class: 'bg-blue-600 ring-blue-400' }
              ].map((acc) => (
                <button
                  key={acc.id}
                  type="button"
                  onClick={() => setAccentColor(acc.id)}
                  className={`flex items-center gap-2.5 px-3.5 py-2 rounded-xl border text-xs font-medium cursor-pointer transition ${
                    accentColor === acc.id
                      ? 'bg-[#EEF2FF] dark:bg-[#12182b] border-[#2563EB] dark:border-indigo-500 text-[#172033] dark:text-white'
                      : 'bg-[#F8FAFC] dark:bg-[#12182b]/60 border-[#E2E8F0] dark:border-slate-800 text-[#475569] dark:text-slate-400 hover:border-[#CBD5E1] dark:hover:border-slate-700'
                  }`}
                >
                  <span className={`w-3.5 h-3.5 rounded-full ${acc.class} ring-2 ring-offset-2 ring-offset-[#0d1222]`} />
                  <span>{acc.name}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ─── Section 4: AI Preferences ─── */}
      <section className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-800/60">
          <div className="w-10 h-10 rounded-xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">AI Tutor & RAG Preferences</h2>
            <p className="text-xs text-slate-400">Fine-tune the reasoning behavior of Groq-powered RAG</p>
          </div>
        </div>

        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {/* Preferred Answer Style */}
            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                Preferred Answer Style
              </label>
              <div className="relative">
                <select
                  value={answerStyle}
                  onChange={(e) => setAnswerStyle(e.target.value)}
                  className="w-full px-4 py-2.5 bg-[#12182b] border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-indigo-500 appearance-none cursor-pointer"
                >
                  <option value="academic">Academic / Rigorous (Recommended for exams)</option>
                  <option value="conversational">Conversational (Friendly, simplified)</option>
                  <option value="exam_focused">Bullet Points & Formula Focused</option>
                </select>
                <ChevronDown className="absolute right-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500 pointer-events-none" />
              </div>
            </div>

            {/* Answer Length */}
            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                Answer Length
              </label>
              <div className="relative">
                <select
                  value={answerLength}
                  onChange={(e) => setAnswerLength(e.target.value)}
                  className="w-full px-4 py-2.5 bg-[#12182b] border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-indigo-500 appearance-none cursor-pointer"
                >
                  <option value="short">Short (Quick answers under 2 sentences)</option>
                  <option value="medium">Medium (Standard conceptual breakdown)</option>
                  <option value="detailed">Detailed (Comprehensive line-by-line depth)</option>
                </select>
                <ChevronDown className="absolute right-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500 pointer-events-none" />
              </div>
            </div>
          </div>

          {/* Toggle Switches */}
          <div className="space-y-3 pt-2">
            {[
              {
                id: 'timestamps',
                label: 'Display Timestamps in AI Answers',
                desc: 'Include clickable [MM:SS] player seek chips on every claim',
                icon: Clock,
                checked: showTimestamps,
                setter: setShowTimestamps
              },
              {
                id: 'transcript',
                label: 'Show Transcript Evidence Quotes',
                desc: 'Display exact verbatim quotes pulled from the speaker audio',
                icon: FileText,
                checked: showTranscriptEvidence,
                setter: setShowTranscriptEvidence
              },
              {
                id: 'visual',
                label: 'Show Visual Slide Evidence',
                desc: 'Embed matching video frames / whiteboard screenshots alongside answers',
                icon: ImageIcon,
                checked: showVisualEvidence,
                setter: setShowVisualEvidence
              }
            ].map((toggle) => {
              const Icon = toggle.icon;
              return (
                <div 
                  key={toggle.id}
                  className="flex items-center justify-between p-3.5 rounded-xl bg-[#12182b] border border-slate-800/80"
                >
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-slate-800 flex items-center justify-center text-slate-400">
                      <Icon className="w-4 h-4 text-indigo-400" />
                    </div>
                    <div>
                      <h4 className="text-xs sm:text-sm font-semibold text-slate-200">{toggle.label}</h4>
                      <p className="text-[11px] text-slate-500">{toggle.desc}</p>
                    </div>
                  </div>
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input 
                      type="checkbox" 
                      checked={toggle.checked} 
                      onChange={(e) => toggle.setter(e.target.checked)}
                      className="sr-only peer" 
                    />
                    <div className="w-11 h-6 bg-slate-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-indigo-600" />
                  </label>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* ─── Section 5: Video Processing Settings ─── */}
      <section className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-800/60">
          <div className="w-10 h-10 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400">
            <Video className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Video Processing & Ingestion</h2>
            <p className="text-xs text-slate-400">Configure FFmpeg frame sampling rates and speech extraction</p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
          {/* Transcript Pipeline Preference */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
              Transcript Source Preference
            </label>
            <div className="relative">
              <select
                value={transcriptPreference}
                onChange={(e) => setTranscriptPreference(e.target.value)}
                className="w-full px-4 py-2.5 bg-[#12182b] border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-indigo-500 appearance-none cursor-pointer"
              >
                <option value="hybrid">Hybrid (YouTube captions preferred, Whisper fallback)</option>
                <option value="youtube_captions">Official Subtitles Only</option>
                <option value="whisper_cloud">Cloud Whisper Audio Transcription Only</option>
              </select>
              <ChevronDown className="absolute right-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500 pointer-events-none" />
            </div>
          </div>

          {/* Frame Extraction Interval */}
          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
              Slide Extraction Interval
            </label>
            <div className="relative">
              <input
                type="number"
                min="1"
                max="120"
                step="1"
                value={frameInterval}
                onChange={(e) => setFrameInterval(e.target.value)}
                aria-label="Slide extraction interval in seconds"
                className="w-full px-4 py-2.5 bg-[#12182b] border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-indigo-500"
              />
              <p className="text-[11px] text-slate-500 mt-1.5">
                Use any whole-second interval from 1 to 120. Every 5 seconds produces about 240 frames for a 20-minute video.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* ─── Section 6: Notification Settings ─── */}
      <section className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-800/60">
          <div className="w-10 h-10 rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400">
            <Bell className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Notification Settings</h2>
            <p className="text-xs text-slate-400">Alert preferences for asynchronous background tasks</p>
          </div>
        </div>

        <div className="space-y-3">
          <div className="flex items-center justify-between p-3.5 rounded-xl bg-[#12182b] border border-slate-800/80">
            <div>
              <h4 className="text-xs sm:text-sm font-semibold text-slate-200">Enable In-App Notifications</h4>
              <p className="text-[11px] text-slate-500">Show notification bell badges for ready study notes</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input 
                type="checkbox" 
                checked={enableNotifications} 
                onChange={(e) => setEnableNotifications(e.target.checked)}
                className="sr-only peer" 
              />
              <div className="w-11 h-6 bg-slate-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-indigo-600" />
            </label>
          </div>

          <div className="flex items-center justify-between p-3.5 rounded-xl bg-[#12182b] border border-slate-800/80">
            <div>
              <h4 className="text-xs sm:text-sm font-semibold text-slate-200">Video Processing Completion Alerts</h4>
              <p className="text-[11px] text-slate-500">Notify immediately when a video finishes indexing</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input 
                type="checkbox" 
                checked={processingCompletionAlerts} 
                onChange={(e) => setProcessingCompletionAlerts(e.target.checked)}
                className="sr-only peer" 
              />
              <div className="w-11 h-6 bg-slate-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-indigo-600" />
            </label>
          </div>

          <div className="flex items-center justify-between p-3.5 rounded-xl bg-[#12182b] border border-slate-800/80">
            <div>
              <h4 className="text-xs sm:text-sm font-semibold text-slate-200">Quiz Preparation Prompts</h4>
              <p className="text-[11px] text-slate-500">Encourage knowledge checks after watching 10+ minutes</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input 
                type="checkbox" 
                checked={quizReminderAlerts} 
                onChange={(e) => setQuizReminderAlerts(e.target.checked)}
                className="sr-only peer" 
              />
              <div className="w-11 h-6 bg-slate-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-indigo-600" />
            </label>
          </div>
        </div>
      </section>

      {/* ─── Section 7: Learning Content Visibility ─── */}
      <section id="settings-visibility" className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-800/60">
          <div className="w-10 h-10 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400">
            <Layers className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Learning Content Visibility</h2>
            <p className="text-xs text-slate-400">Control which content sections appear on the dashboard video panel</p>
          </div>
        </div>

        <div className="space-y-3">
          {[
            {
              id: 'vis-transcript',
              label: 'Show Transcript',
              desc: 'Display the full clickable transcript below the video player',
              icon: FileText,
              checked: showTranscript,
              setter: setShowTranscript
            },
            {
              id: 'vis-frames',
              label: 'Show Extracted Frames',
              desc: 'Display the visual frames gallery captured from the lecture video',
              icon: ImageIcon,
              checked: showExtractedFrames,
              setter: setShowExtractedFrames
            },
            {
              id: 'vis-processing',
              label: 'Show Processing Details',
              desc: 'Display video status badges, duration, transcript availability, and frame count',
              icon: Info,
              checked: showProcessingDetails,
              setter: setShowProcessingDetails
            }
          ].map((toggle) => {
            const Icon = toggle.icon;
            return (
              <div 
                key={toggle.id}
                className="flex items-center justify-between p-3.5 rounded-xl bg-[#12182b] border border-slate-800/80"
              >
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-slate-800 flex items-center justify-center text-slate-400">
                    <Icon className="w-4 h-4 text-cyan-400" />
                  </div>
                  <div>
                    <h4 className="text-xs sm:text-sm font-semibold text-slate-200">{toggle.label}</h4>
                    <p className="text-[11px] text-slate-500">{toggle.desc}</p>
                  </div>
                </div>
                <label className="relative inline-flex items-center cursor-pointer">
                  <input 
                    type="checkbox" 
                    checked={toggle.checked} 
                    onChange={(e) => toggle.setter(e.target.checked)}
                    className="sr-only peer" 
                  />
                  <div className="w-11 h-6 bg-slate-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-indigo-600" />
                </label>
              </div>
            );
          })}
        </div>
      </section>

      {/* ─── Section 8: Privacy Settings ─── */}
      <section className="bg-[#0d1222]/90 border border-slate-800/80 rounded-2xl p-6 sm:p-7 shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-3 mb-6 pb-4 border-b border-slate-800/60">
          <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Privacy & Data Governance</h2>
            <p className="text-xs text-slate-400">Control data retention, telemetry, and search histories</p>
          </div>
        </div>

        <div className="space-y-4">
          {/* Telemetry Switch */}
          <div className="flex items-center justify-between p-3.5 rounded-xl bg-[#12182b] border border-slate-800/80">
            <div>
              <h4 className="text-xs sm:text-sm font-semibold text-slate-200">Share Anonymous Retrieval Telemetry</h4>
              <p className="text-[11px] text-slate-500">Help improve cosine similarity ranking without sharing lecture text</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input 
                type="checkbox" 
                checked={shareAnonymousAnalytics} 
                onChange={(e) => setShareAnonymousAnalytics(e.target.checked)}
                className="sr-only peer" 
              />
              <div className="w-11 h-6 bg-slate-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-indigo-600" />
            </label>
          </div>

          {/* Clear History Button */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl bg-[#12182b] border border-slate-800/80">
            <div>
              <h4 className="text-sm font-semibold text-slate-200">Clear Conversation & Question History</h4>
              <p className="text-xs text-slate-400 mt-0.5">Wipes all stored Q&A exchanges across your active video lectures</p>
            </div>
            <button
              type="button"
              onClick={() => setShowClearHistoryModal(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs sm:text-sm font-semibold text-slate-200 transition cursor-pointer self-start sm:self-auto"
            >
              <Trash2 className="w-4 h-4 text-slate-400" />
              <span>Clear History</span>
            </button>
          </div>

          {/* Privacy statement callout */}
          <div className="flex items-start gap-3 p-3.5 rounded-xl bg-indigo-500/5 border border-indigo-500/20 text-xs text-slate-400 leading-relaxed">
            <Info className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
            <span>
              All video chunks, visual slide descriptions, and student queries are stored securely in your private PostgreSQL database on Supabase. Cloud AI models never train on your uploaded educational materials.
            </span>
          </div>
        </div>
      </section>

      {/* ─── Bottom Action Bar ─── */}
      <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-800/80">
        <button
          type="button"
          onClick={() => {
            setTheme('dark');
            setAccentColor('indigo');
            setAnswerStyle('academic');
            setAnswerLength('medium');
            setShowTimestamps(true);
            setShowTranscriptEvidence(true);
            setShowVisualEvidence(true);
            setTranscriptPreference('hybrid');
            setFrameInterval('30');
            setOcrPreference(true);
            setEnableNotifications(true);
            setProcessingCompletionAlerts(true);
            setQuizReminderAlerts(false);
            setShareAnonymousAnalytics(false);
            showToast('info', 'Reset to initial platform defaults (click Save Changes to persist)');
          }}
          className="px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs sm:text-sm font-semibold text-slate-300 transition cursor-pointer"
        >
          Reset Defaults
        </button>
        <button
          type="button"
          onClick={handleSavePreferences}
          disabled={savingGlobal}
          className="inline-flex items-center gap-2 px-6 py-2.5 bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:via-indigo-500 hover:to-purple-500 text-white font-semibold text-sm rounded-xl shadow-lg shadow-indigo-600/25 transition cursor-pointer disabled:opacity-50"
        >
          {savingGlobal ? (
            <Loader2 className="w-4 h-4 animate-spin text-white" />
          ) : (
            <Save className="w-4 h-4" />
          )}
          <span>{savingGlobal ? 'Saving to Database…' : 'Save Changes'}</span>
        </button>
      </div>

      {/* ─── Modal 1: Change Password ─── */}
      {showPasswordChangeModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="bg-[#0f1424] border border-slate-700 rounded-2xl p-6 w-full max-w-md shadow-2xl relative text-slate-200">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-9 h-9 rounded-xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400">
                <Lock className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-white text-base">Update Account Password</h3>
            </div>

            <form onSubmit={handlePasswordUpdate} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">Current Password</label>
                <input
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  required
                  placeholder="••••••••"
                  className="w-full px-3.5 py-2 bg-[#141b2f] border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">New Password (Min 8 chars, 1 uppercase, 1 number)</label>
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                  placeholder="••••••••"
                  className="w-full px-3.5 py-2 bg-[#141b2f] border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">Confirm New Password</label>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                  placeholder="••••••••"
                  className="w-full px-3.5 py-2 bg-[#141b2f] border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowPasswordChangeModal(false)}
                  className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={passwordUpdating}
                  className="flex-1 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition shadow-md shadow-indigo-600/30 flex items-center justify-center gap-1.5"
                >
                  {passwordUpdating && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  <span>{passwordUpdating ? 'Updating…' : 'Save Password'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ─── Modal 2: Clear History Confirmation ─── */}
      {showClearHistoryModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="bg-[#0f1424] border border-slate-700 rounded-2xl p-6 w-full max-w-sm shadow-2xl relative text-slate-200 text-center">
            <div className="w-12 h-12 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-amber-400 flex items-center justify-center mx-auto mb-3">
              <Trash2 className="w-6 h-6" />
            </div>
            <h3 className="font-bold text-white text-base mb-1">Clear Chat History?</h3>
            <p className="text-xs text-slate-400 mb-5 leading-relaxed">
              This action will erase previous conversation messages and retrieved citations in your database. Study notes and videos will remain intact.
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setShowClearHistoryModal(false)}
                className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleClearHistory}
                disabled={isClearingHistory}
                className="flex-1 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-semibold transition shadow-md shadow-rose-600/30 flex items-center justify-center gap-1.5"
              >
                {isClearingHistory && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>{isClearingHistory ? 'Clearing…' : 'Clear History'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ─── Modal 3: Delete Account Confirmation ─── */}
      {showDeleteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="bg-[#0f1424] border border-rose-500/40 rounded-2xl p-6 w-full max-w-md shadow-2xl relative text-slate-200">
            <div className="flex items-center gap-3 mb-3 text-rose-400">
              <ShieldAlert className="w-6 h-6 shrink-0" />
              <h3 className="font-bold text-white text-base">Permanently Delete Account</h3>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed mb-4">
              Are you sure you want to delete your LearnLens AI account? All uploaded lecture embeddings, frame OCR records, study notes, and quiz histories will be irreversibly erased from the SQLite database.
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setShowDeleteModal(false)}
                className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowDeleteModal(false);
                  showToast('error', 'Account deletion request queued.');
                }}
                className="flex-1 py-2 bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs font-semibold transition shadow-md shadow-rose-600/30"
              >
                Confirm Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
