import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft, User, Palette, Globe2, Sparkles, GraduationCap, Video, ScanText,
  Shield, MonitorSmartphone, Bell, LockKeyhole, HardDrive, HelpCircle, Info,
  Save, RotateCcw, Camera, Trash2, LogOut, Eye, EyeOff, Download, ChevronRight,
  CheckCircle2, AlertCircle, Loader2, KeyRound, Menu, X
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { usePreferences, DEFAULT_PREFERENCES } from '../contexts/PreferencesContext';
import {
  updateUserProfile, updateUserPassword, clearUserChatHistory,
  fetchStorageSummary, exportPersonalData, deleteUserAccount,
  fetchConversations, deleteConversation, fetchVideos, deleteVideo
} from '../services/api';

const SECTIONS = [
  { group: 'GENERAL', items: [
    { id: 'profile', label: 'Profile', icon: User },
    { id: 'appearance', label: 'Appearance', icon: Palette },
    { id: 'language', label: 'Language & Region', icon: Globe2 },
  ]},
  { group: 'AI & LEARNING', items: [
    { id: 'ai', label: 'AI Tutor Preferences', icon: Sparkles },
    { id: 'learning', label: 'Learning Modes', icon: GraduationCap },
  ]},
  { group: 'VIDEO & CONTENT', items: [
    { id: 'video', label: 'Video Processing', icon: Video },
    { id: 'ocr', label: 'OCR & Extraction', icon: ScanText },
  ]},
  { group: 'ACCOUNT', items: [
    { id: 'account', label: 'Account & Security', icon: Shield },
    { id: 'sessions', label: 'Active Sessions', icon: MonitorSmartphone },
  ]},
  { group: 'NOTIFICATIONS', items: [
    { id: 'notifications', label: 'Notification Preferences', icon: Bell },
  ]},
  { group: 'PRIVACY & DATA', items: [
    { id: 'privacy', label: 'Privacy Controls', icon: LockKeyhole },
    { id: 'storage', label: 'Storage Management', icon: HardDrive },
  ]},
  { group: 'SUPPORT', items: [
    { id: 'support', label: 'Help & Feedback', icon: HelpCircle },
    { id: 'about', label: 'About LearnLens AI', icon: Info },
  ]},
];

function Section({ title, description, children, actions }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-[#121827]">
      <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">{title}</h2>
          {description && <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{description}</p>}
        </div>
        {actions}
      </div>
      <div className="p-5">{children}</div>
    </section>
  );
}

function Toggle({ checked, onChange, label, description, disabled = false }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="flex w-full items-center justify-between gap-4 rounded-lg border border-slate-200 px-4 py-3 text-left transition hover:border-indigo-300 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-800 dark:hover:border-indigo-700"
    >
      <span>
        <span className="block text-sm font-medium text-slate-800 dark:text-slate-100">{label}</span>
        {description && <span className="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">{description}</span>}
      </span>
      <span className={`relative h-6 w-11 shrink-0 rounded-full transition ${checked ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'}`}>
        <span className={`absolute top-1 h-4 w-4 rounded-full bg-white shadow transition ${checked ? 'left-6' : 'left-1'}`} />
      </span>
    </button>
  );
}

function OptionCards({ value, onChange, options, columns = 3 }) {
  return (
    <div className={`grid gap-2 ${columns === 2 ? 'grid-cols-2' : columns === 4 ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-1 sm:grid-cols-3'}`}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          className={`rounded-lg border px-3 py-3 text-left transition ${
            value === option.value
              ? 'border-indigo-500 bg-indigo-50 ring-1 ring-indigo-500/20 dark:bg-indigo-500/10'
              : 'border-slate-200 hover:border-slate-300 dark:border-slate-800 dark:hover:border-slate-700'
          }`}
        >
          {option.icon && <option.icon className="mb-2 h-4 w-4 text-indigo-500" />}
          <span className="block text-sm font-semibold text-slate-800 dark:text-slate-100">{option.label}</span>
          {option.description && <span className="mt-1 block text-xs text-slate-500 dark:text-slate-400">{option.description}</span>}
        </button>
      ))}
    </div>
  );
}

function formatBytes(bytes) {
  const value = Number(bytes || 0);
  if (!value) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / (1024 ** index)).toFixed(index ? 1 : 0)} ${units[index]}`;
}

export default function SettingsPage({ onSelectTab }) {
  const { user, updateUser, logout } = useAuth();
  const { preferences, updatePreferences, updateSetting, resetSetting, saving, refreshPreferences } = usePreferences();
  const [activeSection, setActiveSection] = useState('profile');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [draft, setDraft] = useState({ ...DEFAULT_PREFERENCES, ...preferences });
  const [toast, setToast] = useState(null);
  const [globalSaving, setGlobalSaving] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileDirty, setProfileDirty] = useState(false);
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [displayName, setDisplayName] = useState(user?.display_name || '');
  const [avatarData, setAvatarData] = useState(user?.avatar_data || null);

  const [passwordOpen, setPasswordOpen] = useState(false);
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPasswords, setShowPasswords] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');
  const [deleteConfirmation, setDeleteConfirmation] = useState('');
  const [deleteSaving, setDeleteSaving] = useState(false);

  const [storage, setStorage] = useState(null);
  const [storageLoading, setStorageLoading] = useState(false);
  const [conversations, setConversations] = useState([]);
  const [videos, setVideos] = useState([]);
  const [selectedConversation, setSelectedConversation] = useState('');
  const [selectedVideo, setSelectedVideo] = useState('');
  const [privacyBusy, setPrivacyBusy] = useState(false);

  const showToast = (type, message) => {
    setToast({ type, message });
    window.setTimeout(() => setToast(null), 4000);
  };

  useEffect(() => {
    setDraft({ ...DEFAULT_PREFERENCES, ...preferences });
  }, [preferences]);

  useEffect(() => {
    setFullName(user?.full_name || '');
    setDisplayName(user?.display_name || '');
    setAvatarData(user?.avatar_data || null);
  }, [user]);

  useEffect(() => {
    if (activeSection === 'storage' || activeSection === 'privacy') {
      setStorageLoading(true);
      fetchStorageSummary().then(setStorage).catch(() => setStorage(null)).finally(() => setStorageLoading(false));
    }
    if (activeSection === 'privacy') {
      Promise.all([fetchConversations(), fetchVideos()])
        .then(([conv, vid]) => { setConversations(conv || []); setVideos(vid || []); })
        .catch(() => showToast('error', 'Could not load privacy data.'));
    }
  }, [activeSection]);

  const dirty = useMemo(() => JSON.stringify(draft) !== JSON.stringify({ ...DEFAULT_PREFERENCES, ...preferences }), [draft, preferences]);

  const setDraftValue = (key, value) => setDraft((prev) => ({ ...prev, [key]: value }));

  const savePreferences = async () => {
    if (globalSaving) return;
    setGlobalSaving(true);
    try {
      await updatePreferences(draft);
      showToast('success', 'Settings saved successfully.');
      await refreshPreferences();
    } catch (error) {
      showToast('error', error.message || 'Failed to save settings.');
    } finally {
      setGlobalSaving(false);
    }
  };

  const resetCategory = async (keys) => {
    if (!window.confirm('Reset this settings category to its defaults?')) return;
    const next = { ...draft };
    keys.forEach((key) => { next[key] = DEFAULT_PREFERENCES[key]; });
    setDraft(next);
  };

  const handleAvatar = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      showToast('error', 'Choose a JPG, PNG or WebP image.');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      showToast('error', 'Profile image must be 5 MB or smaller.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => { setAvatarData(reader.result); setProfileDirty(true); };
    reader.readAsDataURL(file);
  };

  const saveProfile = async () => {
    if (!fullName.trim() || fullName.trim().length < 2) return showToast('error', 'Full name must be at least 2 characters.');
    setProfileSaving(true);
    try {
      const updated = await updateUserProfile({ full_name: fullName.trim(), display_name: displayName.trim(), avatar_data: avatarData });
      updateUser(updated);
      setProfileDirty(false);
      showToast('success', 'Profile updated successfully.');
    } catch (error) {
      showToast('error', error.message || 'Failed to update profile.');
    } finally {
      setProfileSaving(false);
    }
  };

  const changePassword = async () => {
    if (!currentPassword) return showToast('error', 'Enter your current password.');
    if (newPassword.length < 8) return showToast('error', 'New password must be at least 8 characters.');
    if (newPassword !== confirmPassword) return showToast('error', 'Password confirmation does not match.');
    setPasswordSaving(true);
    try {
      await updateUserPassword({ current_password: currentPassword, new_password: newPassword });
      setPasswordOpen(false);
      setCurrentPassword(''); setNewPassword(''); setConfirmPassword('');
      showToast('success', 'Password changed successfully.');
    } catch (error) {
      showToast('error', error.message || 'Failed to change password.');
    } finally {
      setPasswordSaving(false);
    }
  };

  const deleteAccount = async () => {
    if (deleteConfirmation.trim().toUpperCase() !== 'DELETE') return showToast('error', 'Type DELETE to confirm.');
    setDeleteSaving(true);
    try {
      await deleteUserAccount({ password: deletePassword, confirmation: deleteConfirmation });
      logout();
    } catch (error) {
      showToast('error', error.message || 'Failed to delete account.');
    } finally {
      setDeleteSaving(false);
    }
  };

  const clearHistory = async () => {
    if (!window.confirm('Clear all AI conversation history? Uploaded videos and transcripts will remain.')) return;
    setPrivacyBusy(true);
    try { await clearUserChatHistory(); showToast('success', 'Conversation history cleared.'); }
    catch (error) { showToast('error', error.message || 'Failed to clear history.'); }
    finally { setPrivacyBusy(false); }
  };

  const clearSelectedConversation = async () => {
    if (!selectedConversation) return showToast('error', 'Select a conversation first.');
    if (!window.confirm('Delete this selected conversation?')) return;
    setPrivacyBusy(true);
    try { await deleteConversation(Number(selectedConversation)); setConversations((items) => items.filter((item) => item.id !== Number(selectedConversation))); setSelectedConversation(''); showToast('success', 'Conversation deleted.'); }
    catch (error) { showToast('error', error.message || 'Failed to delete conversation.'); }
    finally { setPrivacyBusy(false); }
  };

  const deleteSelectedVideo = async () => {
    if (!selectedVideo) return showToast('error', 'Select a video first.');
    if (!window.confirm('Delete this video and its transcripts, frames and embeddings?')) return;
    setPrivacyBusy(true);
    try { await deleteVideo(Number(selectedVideo)); setVideos((items) => items.filter((item) => item.id !== Number(selectedVideo))); setSelectedVideo(''); showToast('success', 'Video and associated data deleted.'); }
    catch (error) { showToast('error', error.message || 'Failed to delete video.'); }
    finally { setPrivacyBusy(false); }
  };

  const exportData = async () => {
    try {
      const blob = await exportPersonalData();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `learnlens-data-${new Date().toISOString().slice(0, 10)}.json`;
      link.click();
      URL.revokeObjectURL(url);
      showToast('success', 'Personal data exported.');
    } catch (error) {
      showToast('error', error.message || 'Failed to export data.');
    }
  };

  const applyAppearance = async (key, value) => {
    setDraftValue(key, value);
    try { await updateSetting(key, value); } catch (error) { showToast('error', error.message || 'Failed to save appearance setting.'); }
  };

  const passwordScore = [
    newPassword.length >= 8,
    /[A-Z]/.test(newPassword),
    /[a-z]/.test(newPassword),
    /\d/.test(newPassword),
  ].filter(Boolean).length;

  const initials = (fullName || user?.email || 'U').trim().split(/\s+/).map((part) => part[0]).join('').slice(0, 2).toUpperCase();

  const renderContent = () => {
    switch (activeSection) {
      case 'profile':
        return (
          <Section title="Profile" description="Manage the identity shown with your LearnLens AI account."
            actions={profileDirty && <span className="flex items-center gap-1.5 text-xs font-medium text-amber-600 dark:text-amber-400"><span className="h-2 w-2 rounded-full bg-amber-500" /> Unsaved changes</span>}
          >
            <div className="grid gap-6 md:grid-cols-[160px_minmax(0,1fr)]">
              <div>
                <div className="mx-auto flex h-28 w-28 items-center justify-center overflow-hidden rounded-2xl border border-slate-200 bg-indigo-600 text-2xl font-bold text-white md:mx-0 dark:border-slate-700">
                  {avatarData ? <img src={avatarData} alt="Profile" className="h-full w-full object-cover" /> : initials}
                </div>
                <div className="mt-3 flex items-center justify-center gap-2 md:justify-start">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
                    <Camera className="h-3.5 w-3.5" /> Change
                    <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleAvatar} className="hidden" />
                  </label>
                  {avatarData && <button type="button" onClick={() => { setAvatarData(null); setProfileDirty(true); }} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"><Trash2 className="h-4 w-4" /></button>}
                </div>
                <p className="mt-2 text-center text-[11px] text-slate-500 md:text-left">JPG, PNG or WebP · 5 MB max</p>
              </div>
              <div className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="text-xs font-semibold text-slate-600 dark:text-slate-300">Full name
                    <input value={fullName} onChange={(e) => { setFullName(e.target.value); setProfileDirty(true); }} className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-[#0d121f] dark:text-white" />
                  </label>
                  <label className="text-xs font-semibold text-slate-600 dark:text-slate-300">Display name
                    <input value={displayName} onChange={(e) => { setDisplayName(e.target.value); setProfileDirty(true); }} placeholder={fullName || 'Optional'} className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-[#0d121f] dark:text-white" />
                  </label>
                </div>
                <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">Email address
                  <input value={user?.email || ''} disabled className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400" />
                </label>
                <p className="text-xs text-slate-500">Account created {user?.created_at ? new Date(user.created_at).toLocaleDateString() : '—'}</p>
                <div className="flex gap-2">
                  <button type="button" onClick={saveProfile} disabled={!profileDirty || profileSaving} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"><Save className="h-4 w-4" /> {profileSaving ? 'Saving…' : 'Save profile'}</button>
                  {profileDirty && <button type="button" onClick={() => { setFullName(user?.full_name || ''); setDisplayName(user?.display_name || ''); setAvatarData(user?.avatar_data || null); setProfileDirty(false); }} className="rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-600 dark:border-slate-700 dark:text-slate-300">Cancel</button>}
                </div>
              </div>
            </div>
          </Section>
        );
      case 'appearance':
        return (
          <div className="space-y-4">
            <Section title="Theme" description="Choose how LearnLens AI appears across every page."
              actions={<button type="button" onClick={() => resetCategory(['theme','accentColor','fontSize','density','sidebarPreference','reduceAnimations'])} className="text-xs font-semibold text-slate-500 hover:text-slate-800 dark:text-slate-400"><RotateCcw className="mr-1 inline h-3.5 w-3.5" /> Reset</button>}
            >
              <OptionCards value={draft.theme} onChange={(value) => applyAppearance('theme', value)} columns={3} options={[{value:'light',label:'Light',description:'Bright interface'}, {value:'dark',label:'Dark',description:'Low-light interface'}, {value:'system',label:'System',description:'Follow device'}]} />
              <div className="mt-5">
                <p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Accent colour</p>
                <OptionCards value={draft.accentColor} onChange={(value) => applyAppearance('accentColor', value)} columns={4} options={[{value:'indigo',label:'Royal Indigo'}, {value:'purple',label:'Cosmic Purple'}, {value:'blue',label:'Electric Blue'}, {value:'emerald',label:'Emerald Green'}]} />
              </div>
            </Section>
            <Section title="Interface">
              <div className="grid gap-5 sm:grid-cols-2">
                <div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Font size</p><OptionCards value={draft.fontSize || 'medium'} onChange={(value) => applyAppearance('fontSize', value)} columns={3} options={[{value:'small',label:'Small'}, {value:'medium',label:'Medium'}, {value:'large',label:'Large'}]} /></div>
                <div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Interface density</p><OptionCards value={draft.density || 'comfortable'} onChange={(value) => applyAppearance('density', value)} columns={2} options={[{value:'comfortable',label:'Comfortable'}, {value:'compact',label:'Compact'}]} /></div>
              </div>
              <div className="mt-5 grid gap-3 sm:grid-cols-2">
                <Toggle checked={draft.reduceAnimations || false} onChange={(value) => applyAppearance('reduceAnimations', value)} label="Reduce animations" description="Minimize interface motion" />
                <div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Sidebar preference</p><OptionCards value={draft.sidebarPreference || 'expanded'} onChange={(value) => applyAppearance('sidebarPreference', value)} columns={2} options={[{value:'expanded',label:'Expanded'}, {value:'collapsed',label:'Collapsed'}]} /></div>
              </div>
            </Section>
          </div>
        );
      case 'language':
        return <Section title="Language & Region" description="Configure the default language used for AI responses."><div className="max-w-xl"><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">AI response language</p><OptionCards value={draft.language || 'automatic'} onChange={(value) => setDraftValue('language', value)} columns={3} options={[{value:'automatic',label:'Automatic'}, {value:'english',label:'English'}, {value:'tamil',label:'Tamil'}]} /></div><div className="mt-5 flex justify-end"><button type="button" onClick={savePreferences} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white"><Save className="h-4 w-4" /> Save language</button></div></Section>;
      case 'ai':
      case 'learning':
        return (
          <div className="space-y-4">
            {activeSection === 'learning' ? (
              <Section title="Learning Modes" description="Choose how the AI approaches a question.">
                <OptionCards value={draft.learningMode || 'study'} onChange={(value) => setDraftValue('learningMode', value)} columns={2} options={[
                  {value:'study',label:'Study Mode',description:'Detailed explanations and exam takeaways'},
                  {value:'quick',label:'Quick Learning',description:'Concise essentials'},
                  {value:'deep',label:'Deep Learning',description:'Step-by-step reasoning and examples'},
                  {value:'coding',label:'Coding Assistant',description:'Code, debugging and technical guidance'},
                ]} />
              </Section>
            ) : (
              <>
                <Section title="Response Style" description="Control the tone and depth of AI answers."
                  actions={<button type="button" onClick={() => resetCategory(['answerStyle','answerLength','language','responseFormat','includeExamples','includeCodeExamples','explainTechnicalTerms','showTimestamps','showTranscriptEvidence','showVisualEvidence'])} className="text-xs font-semibold text-slate-500"><RotateCcw className="mr-1 inline h-3.5 w-3.5" /> Reset</button>}
                >
                  <div className="grid gap-5 lg:grid-cols-2">
                    <div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Answer style</p><OptionCards value={draft.answerStyle || 'academic'} onChange={(value) => setDraftValue('answerStyle', value)} columns={2} options={[{value:'simple',label:'Simple'}, {value:'academic',label:'Academic'}, {value:'beginner',label:'Beginner Friendly'}, {value:'technical',label:'Detailed Technical'}, {value:'exam',label:'Exam Oriented'}]} /></div>
                    <div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Answer length</p><OptionCards value={draft.answerLength || 'medium'} onChange={(value) => setDraftValue('answerLength', value)} columns={3} options={[{value:'short',label:'Short'}, {value:'medium',label:'Medium'}, {value:'detailed',label:'Detailed'}]} /></div>
                  </div>
                  <div className="mt-5 grid gap-5 lg:grid-cols-2">
                    <div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Response format</p><OptionCards value={draft.responseFormat || 'paragraphs'} onChange={(value) => setDraftValue('responseFormat', value)} columns={3} options={[{value:'paragraphs',label:'Paragraphs'}, {value:'bullets',label:'Bullet Points'}, {value:'structured',label:'Structured'}]} /></div>
                    <div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Response language</p><OptionCards value={draft.language || 'automatic'} onChange={(value) => setDraftValue('language', value)} columns={3} options={[{value:'automatic',label:'Automatic'}, {value:'english',label:'English'}, {value:'tamil',label:'Tamil'}]} /></div>
                  </div>
                </Section>
                <Section title="Content & Evidence">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Toggle checked={draft.includeExamples ?? true} onChange={(value) => setDraftValue('includeExamples', value)} label="Include examples" />
                    <Toggle checked={draft.includeCodeExamples ?? false} onChange={(value) => setDraftValue('includeCodeExamples', value)} label="Include code examples" />
                    <Toggle checked={draft.explainTechnicalTerms ?? true} onChange={(value) => setDraftValue('explainTechnicalTerms', value)} label="Explain technical terms" />
                    <Toggle checked={draft.showTimestamps ?? true} onChange={(value) => setDraftValue('showTimestamps', value)} label="Show clickable timestamps" />
                    <Toggle checked={draft.showTranscriptEvidence ?? true} onChange={(value) => setDraftValue('showTranscriptEvidence', value)} label="Show transcript evidence" />
                    <Toggle checked={draft.showVisualEvidence ?? true} onChange={(value) => setDraftValue('showVisualEvidence', value)} label="Show visual slide evidence" />
                  </div>
                </Section>
              </>
            )}
            <div className="flex items-center justify-end gap-3">
              {dirty && <span className="text-xs font-medium text-amber-600 dark:text-amber-400">Unsaved changes</span>}
              <button type="button" onClick={savePreferences} disabled={globalSaving || saving} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"><Save className="h-4 w-4" /> {globalSaving ? 'Saving…' : 'Save Changes'}</button>
            </div>
          </div>
        );
      case 'video':
        return <Section title="Video Processing" description="These settings apply to future uploads and YouTube processing jobs."
          actions={<button type="button" onClick={() => resetCategory(['transcriptPreference','frameInterval','audioTranscription','autoLanguageDetection'])} className="text-xs font-semibold text-slate-500"><RotateCcw className="mr-1 inline h-3.5 w-3.5" /> Reset</button>}
        ><div className="grid gap-5 lg:grid-cols-2"><div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Transcript source</p><OptionCards value={draft.transcriptPreference || 'hybrid'} onChange={(value) => setDraftValue('transcriptPreference', value)} columns={3} options={[{value:'captions',label:'YouTube Captions'}, {value:'whisper',label:'Whisper'}, {value:'hybrid',label:'Hybrid'}]} /></div><div><p className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Frame interval</p><OptionCards value={String(draft.frameInterval || 10)} onChange={(value) => setDraftValue('frameInterval', value)} columns={5} options={[5,10,15,30,60].map((n) => ({value:String(n),label:`${n}s`}))} /></div></div><div className="mt-5 grid gap-3 sm:grid-cols-2"><Toggle checked={draft.audioTranscription ?? true} onChange={(value) => setDraftValue('audioTranscription', value)} label="Audio transcription" /><Toggle checked={draft.autoLanguageDetection ?? true} onChange={(value) => setDraftValue('autoLanguageDetection', value)} label="Automatic language detection" /></div><div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900"><p className="text-xs font-semibold text-slate-700 dark:text-slate-200">Frame extraction estimate</p><div className="mt-3 grid grid-cols-3 gap-2">{[5,10,30].map((interval) => <div key={interval} className="text-center"><strong className="block text-lg text-indigo-600">{Math.floor((20 * 60) / interval)}</strong><span className="text-xs text-slate-500">{interval}-second interval</span></div>)}</div><p className="mt-3 text-[11px] text-slate-500">Estimate for a 20-minute video. Selected interval: {draft.frameInterval || 10}s ({Math.floor((20 * 60) / Number(draft.frameInterval || 10))} frames).</p></div><div className="mt-5 flex justify-end"><button type="button" onClick={savePreferences} disabled={globalSaving} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white"><Save className="h-4 w-4" /> Save processing settings</button></div></Section>;
      case 'ocr':
        return <Section title="OCR & Extraction" description="OCR and visual extraction settings supported by the existing processing pipeline."><div className="grid gap-3 sm:grid-cols-2"><Toggle checked={draft.ocrPreference ?? true} onChange={(value) => setDraftValue('ocrPreference', value)} label="Enable OCR" /><Toggle checked={draft.slideTextExtraction ?? true} onChange={(value) => setDraftValue('slideTextExtraction', value)} label="Extract slide text" /><Toggle checked={draft.diagramDetection ?? true} onChange={(value) => setDraftValue('diagramDetection', value)} label="Detect diagrams" /><Toggle checked={draft.codeDetection ?? true} onChange={(value) => setDraftValue('codeDetection', value)} label="Detect code snippets" /></div><p className="mt-4 text-xs text-slate-500">Extraction preferences are saved for future jobs. The existing frame processing pipeline remains responsible for OCR and visual analysis.</p><div className="mt-5 flex justify-end"><button type="button" onClick={savePreferences} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white"><Save className="h-4 w-4" /> Save extraction settings</button></div></Section>;
      case 'account':
        return <div className="space-y-4"><Section title="Password" description="Change the password used to sign in."><button type="button" onClick={() => setPasswordOpen(true)} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 dark:border-slate-700 dark:text-slate-200"><KeyRound className="h-4 w-4" /> Change password</button></Section><Section title="Sign out"><div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"><p className="text-sm text-slate-500">Sign out of LearnLens AI on this device.</p><button type="button" onClick={logout} className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 dark:border-slate-700 dark:text-slate-200"><LogOut className="h-4 w-4" /> Sign out</button></div></Section><Section title="Delete account" description="Permanently delete this account and associated application data."><button type="button" onClick={() => setDeleteOpen(true)} className="inline-flex items-center gap-2 rounded-lg border border-rose-300 px-4 py-2.5 text-sm font-semibold text-rose-600 dark:border-rose-900 dark:text-rose-400"><Trash2 className="h-4 w-4" /> Delete account</button></Section></div>;
      case 'sessions':
        return <Section title="Active Sessions" description="Current authentication session"><div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"><div className="flex items-center gap-3"><div className="rounded-lg bg-emerald-50 p-2 text-emerald-600 dark:bg-emerald-500/10"><MonitorSmartphone className="h-5 w-5" /></div><div><p className="text-sm font-semibold text-slate-800 dark:text-white">This device</p><p className="text-xs text-slate-500">JWT authentication · active now</p></div></div></div><p className="mt-4 text-xs text-slate-500">The application uses stateless JWT sessions and does not maintain a server-side session registry. Sign-out from all devices is therefore unavailable.</p></Section>;
      case 'notifications':
        return <div className="space-y-4"><Section title="Notification Events" description="Choose which events should create notifications."
          actions={<button type="button" onClick={() => resetCategory(['processingCompleted','processingFailed','notesGenerated','quizCompleted','aiTaskCompleted','aiTaskFailed','securityAlerts'])} className="text-xs font-semibold text-slate-500"><RotateCcw className="mr-1 inline h-3.5 w-3.5" /> Reset</button>}
        ><div className="grid gap-3 sm:grid-cols-2">{[['processingCompleted','Video processing completed'],['processingFailed','Video processing failed'],['notesGenerated','Study notes generated'],['quizCompleted','Quiz generation completed'],['aiTaskCompleted','AI task completed'],['aiTaskFailed','AI task failed'],['securityAlerts','Account security alerts']].map(([key,label]) => <Toggle key={key} checked={draft[key] ?? (key === 'securityAlerts' || key === 'processingCompleted')} onChange={(value) => setDraftValue(key, value)} label={label} />)}</div></Section><Section title="Channels"><div className="space-y-3"><Toggle checked={draft.inAppNotifications ?? true} onChange={(value) => setDraftValue('inAppNotifications', value)} label="In-app notifications" description="Available for application events" /><Toggle checked={draft.emailNotifications ?? false} onChange={(value) => setDraftValue('emailNotifications', value)} label="Email notifications" description="Not available until an email delivery service is configured" disabled /><Toggle checked={draft.browserNotifications ?? false} onChange={async (value) => { if (value && 'Notification' in window) await Notification.requestPermission(); setDraftValue('browserNotifications', value); }} label="Browser notifications" description={'Notification' in window ? `Browser permission: ${Notification.permission}` : 'Browser notifications are unavailable'} /></div></Section><div className="flex justify-end"><button type="button" onClick={savePreferences} className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white"><Save className="h-4 w-4" /> Save notifications</button></div></div>;
      case 'privacy':
        return <div className="space-y-4"><Section title="Conversation History" description="Clear chat data without deleting uploaded video resources."><button type="button" disabled={privacyBusy} onClick={clearHistory} className="rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 dark:border-slate-700 dark:text-slate-200">Clear all AI history</button></Section><Section title="Selected Conversation"><div className="flex flex-col gap-3 sm:flex-row"><select value={selectedConversation} onChange={(e) => setSelectedConversation(e.target.value)} className="min-w-0 flex-1 rounded-lg border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-[#0d121f] dark:text-white"><option value="">Select a conversation</option>{conversations.map((item) => <option key={item.id} value={item.id}>{item.title || `Conversation ${item.id}`}</option>)}</select><button type="button" onClick={clearSelectedConversation} className="rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 dark:border-slate-700 dark:text-slate-200">Delete conversation</button></div></Section><Section title="Uploaded Videos" description="Deleting a video also removes its transcripts, frames and embeddings."><div className="flex flex-col gap-3 sm:flex-row"><select value={selectedVideo} onChange={(e) => setSelectedVideo(e.target.value)} className="min-w-0 flex-1 rounded-lg border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-[#0d121f] dark:text-white"><option value="">Select a video</option>{videos.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select><button type="button" onClick={deleteSelectedVideo} className="rounded-lg border border-rose-300 px-4 py-2.5 text-sm font-semibold text-rose-600 dark:border-rose-900 dark:text-rose-400">Delete video</button></div></Section><Section title="Personal Data"><button type="button" onClick={exportData} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 dark:border-slate-700 dark:text-slate-200"><Download className="h-4 w-4" /> Export personal data</button></Section></div>;
      case 'storage':
        return <Section title="Storage Management" description="Measured from the authenticated user's videos and processing resources.">{storageLoading ? <div className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Loading storage metrics…</div> : storage ? <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{[
          ['Uploaded videos',storage.uploadedVideos],['Total duration',`${Math.floor(storage.totalDurationSeconds / 60)} min`],['Extracted frames',storage.extractedFrames],['Transcript chunks',storage.transcriptChunks],
        ].map(([label,value]) => <div key={label} className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-xl font-semibold text-slate-900 dark:text-white">{value}</p></div>)}</div> : <p className="text-sm text-slate-500">Storage metrics are unavailable.</p>}<div className="mt-5 space-y-3"><div className="flex items-center justify-between text-sm"><span className="text-slate-600 dark:text-slate-300">Video files</span><strong>{storage ? formatBytes(storage.videoFileBytes) : 'Unavailable'}</strong></div><div className="flex items-center justify-between text-sm"><span className="text-slate-600 dark:text-slate-300">Extracted frames</span><strong>{storage ? formatBytes(storage.frameFileBytes) : 'Unavailable'}</strong></div><div className="flex items-center justify-between text-sm"><span className="text-slate-600 dark:text-slate-300">Database storage</span><strong>Unavailable</strong></div></div></Section>;
      case 'support':
        return <div className="space-y-4"><Section title="Frequently Asked Questions"><div className="space-y-3 text-sm text-slate-600 dark:text-slate-300"><details className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"><summary className="cursor-pointer font-semibold">How do I upload a lecture?</summary><p className="mt-2 text-sm text-slate-500">Use the Upload or YouTube page from the main navigation.</p></details><details className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"><summary className="cursor-pointer font-semibold">Why isn't my video ready?</summary><p className="mt-2 text-sm text-slate-500">Processing depends on transcription and frame extraction. Use the video status view for the current stage.</p></details></div></Section><Section title="Feedback"><p className="text-sm text-slate-500">This build has no configured support or feedback service. Feedback submission is not fake-enabled.</p></Section></div>;
      case 'about':
        return <Section title="About LearnLens AI" description="Video-based learning powered by grounded AI retrieval."><dl className="grid gap-4 text-sm sm:grid-cols-2"><div><dt className="text-slate-500">Application</dt><dd className="mt-1 font-semibold text-slate-900 dark:text-white">LearnLens AI</dd></div><div><dt className="text-slate-500">AI provider</dt><dd className="mt-1 font-semibold text-slate-900 dark:text-white">Groq</dd></div></dl></Section>;
      default:
        return null;
    }
  };

  return (
    <div className="h-full overflow-y-auto bg-slate-50 dark:bg-[#0b0f19]">
      {toast && <div className={`fixed right-4 top-20 z-[70] flex items-center gap-2 rounded-lg border px-4 py-3 text-sm font-medium shadow-xl ${toast.type === 'success' ? 'border-emerald-200 bg-white text-emerald-700 dark:border-emerald-900 dark:bg-[#121827] dark:text-emerald-300' : 'border-rose-200 bg-white text-rose-700 dark:border-rose-900 dark:bg-[#121827] dark:text-rose-300'}`}>{toast.type === 'success' ? <CheckCircle2 className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}{toast.message}</div>}
      <div className="mx-auto max-w-[1180px] px-3 py-4 sm:px-5 sm:py-6">
        <header className="mb-5 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => onSelectTab?.('dashboard')} className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:bg-[#121827] dark:text-slate-300"><ArrowLeft className="h-4 w-4" /></button>
            <div><p className="text-xs text-slate-500">Dashboard <ChevronRight className="mx-1 inline h-3 w-3" /> Settings</p><h1 className="mt-0.5 text-xl font-bold text-slate-950 dark:text-white">Settings</h1></div>
          </div>
          <div className="flex items-center gap-2">
            {dirty && <span className="hidden text-xs font-medium text-amber-600 sm:block">Unsaved changes</span>}
            <button type="button" onClick={savePreferences} disabled={!dirty || globalSaving || saving} className="hidden items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50 sm:inline-flex"><Save className="h-4 w-4" /> {globalSaving ? 'Saving…' : 'Save Changes'}</button>
            <button type="button" onClick={() => setMobileNavOpen(true)} className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white sm:hidden dark:border-slate-800 dark:bg-[#121827]"><Menu className="h-4 w-4" /></button>
          </div>
        </header>
        <p className="-mt-3 mb-5 text-sm text-slate-500">Manage your account, learning experience and application preferences.</p>
        <div className="grid gap-5 lg:grid-cols-[220px_minmax(0,1fr)]">
          <aside className="hidden lg:block">
            <div className="sticky top-0 max-h-[calc(100dvh-120px)] overflow-y-auto rounded-xl border border-slate-200 bg-white p-2 shadow-sm dark:border-slate-800 dark:bg-[#121827]">
              {SECTIONS.map((group) => <div key={group.group} className="mb-2"><p className="px-2 pb-1 pt-2 text-[10px] font-bold tracking-[0.12em] text-slate-400">{group.group}</p>{group.items.map((item) => { const Icon = item.icon; return <button key={item.id} type="button" onClick={() => setActiveSection(item.id)} className={`mb-0.5 flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm transition ${activeSection === item.id ? 'bg-indigo-50 font-semibold text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300' : 'text-slate-600 hover:bg-slate-50 dark:text-slate-400 dark:hover:bg-slate-800/60'}`}><Icon className="h-4 w-4" />{item.label}</button>; })}</div>)}
            </div>
          </aside>
          <main className="min-w-0 pb-8">{renderContent()}</main>
        </div>
      </div>

      {mobileNavOpen && <div className="fixed inset-0 z-[80] lg:hidden"><button type="button" aria-label="Close settings navigation" className="absolute inset-0 bg-black/40" onClick={() => setMobileNavOpen(false)} /><aside className="absolute left-0 top-0 h-full w-[280px] overflow-y-auto bg-white p-3 shadow-xl dark:bg-[#121827]"><div className="mb-2 flex items-center justify-between px-2"><span className="font-semibold">Settings</span><button type="button" onClick={() => setMobileNavOpen(false)}><X className="h-5 w-5" /></button></div>{SECTIONS.map((group) => <div key={group.group}><p className="px-2 py-2 text-[10px] font-bold tracking-wider text-slate-400">{group.group}</p>{group.items.map((item) => { const Icon = item.icon; return <button key={item.id} type="button" onClick={() => { setActiveSection(item.id); setMobileNavOpen(false); }} className={`mb-0.5 flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-sm ${activeSection === item.id ? 'bg-indigo-50 font-semibold text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300' : 'text-slate-600 dark:text-slate-400'}`}><Icon className="h-4 w-4" />{item.label}</button>; })}</div>)}</aside></div>}

      {passwordOpen && <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/50 p-4"><div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-2xl dark:border-slate-800 dark:bg-[#121827]"><div className="mb-4 flex items-center justify-between"><h2 className="font-semibold text-slate-900 dark:text-white">Change password</h2><button type="button" onClick={() => setPasswordOpen(false)}><X className="h-5 w-5" /></button></div><div className="space-y-3"><label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">Current password<div className="relative mt-1.5"><input type={showPasswords ? 'text' : 'password'} value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2.5 pr-10 text-sm dark:border-slate-700 dark:bg-[#0d121f]" /><button type="button" onClick={() => setShowPasswords((v) => !v)} className="absolute right-3 top-2.5">{showPasswords ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button></div></label><label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">New password<input type={showPasswords ? 'text' : 'password'} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-[#0d121f]" /></label><div className="flex gap-1">{[1,2,3,4].map((score) => <span key={score} className={`h-1.5 flex-1 rounded ${score <= passwordScore ? (passwordScore >= 4 ? 'bg-emerald-500' : passwordScore >= 2 ? 'bg-amber-500' : 'bg-rose-500') : 'bg-slate-200 dark:bg-slate-700'}`} />)}</div><label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">Confirm password<input type={showPasswords ? 'text' : 'password'} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-[#0d121f]" /></label></div><div className="mt-5 flex justify-end gap-2"><button type="button" onClick={() => setPasswordOpen(false)} className="rounded-lg px-4 py-2.5 text-sm font-semibold text-slate-600">Cancel</button><button type="button" onClick={changePassword} disabled={passwordSaving} className="rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white">{passwordSaving ? 'Updating…' : 'Update password'}</button></div></div></div>}

      {deleteOpen && <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/50 p-4"><div className="w-full max-w-md rounded-xl border border-rose-200 bg-white p-5 shadow-2xl dark:border-rose-900 dark:bg-[#121827]"><div className="mb-4 flex items-center gap-3"><div className="rounded-lg bg-rose-50 p-2 text-rose-600 dark:bg-rose-500/10"><AlertCircle className="h-5 w-5" /></div><h2 className="font-semibold text-slate-900 dark:text-white">Delete account</h2></div><p className="text-sm text-slate-600 dark:text-slate-300">This permanently deletes your profile, uploaded videos, transcripts, frames, conversations and preferences.</p><div className="mt-4 space-y-3"><input type="password" value={deletePassword} onChange={(e) => setDeletePassword(e.target.value)} placeholder="Current password" className="w-full rounded-lg border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-[#0d121f]" /><input value={deleteConfirmation} onChange={(e) => setDeleteConfirmation(e.target.value)} placeholder="Type DELETE" className="w-full rounded-lg border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-[#0d121f]" /></div><div className="mt-5 flex justify-end gap-2"><button type="button" onClick={() => setDeleteOpen(false)} className="rounded-lg px-4 py-2.5 text-sm font-semibold text-slate-600">Cancel</button><button type="button" onClick={deleteAccount} disabled={deleteSaving} className="rounded-lg bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white">{deleteSaving ? 'Deleting…' : 'Delete account'}</button></div></div></div>}
    </div>
  );
}
