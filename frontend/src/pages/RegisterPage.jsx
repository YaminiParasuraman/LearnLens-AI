import React, { useState, useMemo } from 'react';
import { 
  GraduationCap, 
  Mail, 
  Lock, 
  User, 
  Eye, 
  EyeOff, 
  ArrowRight, 
  Loader2, 
  Sparkles,
  Check,
  X,
  AlertCircle,
  ShieldCheck,
  FileText
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import ThemeToggle from '../components/common/ThemeToggle';

export default function RegisterPage({ onNavigate }) {
  const { register } = useAuth();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [agreeTerms, setAgreeTerms] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [showTermsModal, setShowTermsModal] = useState(false);

  // Dynamic password strength evaluation
  const passwordChecks = useMemo(() => {
    return {
      length: password.length >= 8,
      uppercase: /[A-Z]/.test(password),
      lowercase: /[a-z]/.test(password),
      number: /[0-9]/.test(password),
      special: /[^A-Za-z0-9]/.test(password)
    };
  }, [password]);

  const strengthScore = useMemo(() => {
    let score = 0;
    if (passwordChecks.length) score += 1;
    if (passwordChecks.uppercase) score += 1;
    if (passwordChecks.lowercase) score += 1;
    if (passwordChecks.number) score += 1;
    if (passwordChecks.special) score += 1;
    return score;
  }, [passwordChecks]);

  const strengthConfig = useMemo(() => {
    if (!password) return { label: 'None', color: 'bg-slate-700', text: 'text-slate-500', width: 'w-0' };
    if (strengthScore <= 2) return { label: 'Weak', color: 'bg-rose-500', text: 'text-rose-400', width: 'w-1/4' };
    if (strengthScore === 3) return { label: 'Fair', color: 'bg-amber-500', text: 'text-amber-400', width: 'w-2/4' };
    if (strengthScore === 4) return { label: 'Good', color: 'bg-indigo-500', text: 'text-indigo-400', width: 'w-3/4' };
    return { label: 'Strong', color: 'bg-emerald-500', text: 'text-emerald-400', width: 'w-full' };
  }, [strengthScore, password]);

  const validateForm = () => {
    const errors = {};
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    if (!fullName.trim() || fullName.trim().length < 2) {
      errors.fullName = 'Full name must be at least 2 characters.';
    }

    if (!email.trim()) {
      errors.email = 'Email address is required.';
    } else if (!emailRegex.test(email.trim())) {
      errors.email = 'Please enter a valid email address.';
    }

    if (!password) {
      errors.password = 'Password is required.';
    } else if (password.length < 8) {
      errors.password = 'Password must be at least 8 characters long.';
    } else if (!passwordChecks.uppercase) {
      errors.password = 'Include at least one uppercase letter (A-Z).';
    } else if (!passwordChecks.lowercase) {
      errors.password = 'Include at least one lowercase letter (a-z).';
    } else if (!passwordChecks.number) {
      errors.password = 'Include at least one numeric digit (0-9).';
    }

    if (!confirmPassword) {
      errors.confirmPassword = 'Confirm your password.';
    } else if (password !== confirmPassword) {
      errors.confirmPassword = 'Passwords do not match.';
    }

    if (!agreeTerms) {
      errors.agreeTerms = 'You must accept the Terms and Conditions to register.';
    }

    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!validateForm()) {
      return;
    }

    setLoading(true);
    try {
      await register(fullName.trim(), email.trim(), password);
    } catch (err) {
      setError(err.message || 'Registration failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-[100dvh] bg-[#070a13] relative flex items-center justify-center p-4 sm:p-6 lg:p-8 overflow-hidden select-none">
      {/* Top right theme toggle */}
      <div className="absolute top-4 right-4 z-20">
        <ThemeToggle />
      </div>

      {/* ─── Ambient Glow Architecture (matching Login) ─── */}
      <div className="absolute inset-0 pointer-events-none overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-b from-[#0b0f1e] via-[#090d1a] to-[#05070d]" />
        
        {/* Top-right violet orb */}
        <div className="absolute -top-32 -right-32 w-[520px] h-[520px] bg-gradient-to-bl from-purple-700/25 via-indigo-600/20 to-transparent rounded-full blur-[110px]" />
        
        {/* Left deep indigo nebula */}
        <div className="absolute top-1/2 -left-36 -translate-y-1/2 w-[600px] h-[600px] bg-gradient-to-tr from-indigo-800/20 via-purple-900/25 to-blue-900/15 rounded-full blur-[130px]" />

        {/* Bottom subtle blue glow */}
        <div className="absolute -bottom-40 right-1/4 w-[480px] h-[480px] bg-gradient-to-t from-blue-600/15 via-indigo-950/20 to-transparent rounded-full blur-[120px]" />

        {/* Dot pattern */}
        <div 
          className="absolute inset-0 opacity-[0.035]"
          style={{
            backgroundImage: `radial-gradient(circle at 1px 1px, #a5b4fc 1px, transparent 0)`,
            backgroundSize: '36px 36px'
          }}
        />
      </div>

      {/* ─── Centered Card Container ─── */}
      <div className="w-full max-w-[480px] relative z-10 py-6">
        {/* Brand Header */}
        <div className="text-center mb-6">
          <div className="inline-flex items-center justify-center relative mb-3 group cursor-default">
            <div className="absolute -inset-1.5 bg-gradient-to-r from-blue-600 via-indigo-500 to-purple-600 rounded-3xl blur-md opacity-75 group-hover:opacity-100 transition duration-300" />
            <div className="relative w-14 h-14 rounded-2xl bg-gradient-to-tr from-[#161c33] to-[#0f1424] border border-indigo-400/30 flex items-center justify-center text-white shadow-2xl shadow-indigo-950">
              <GraduationCap className="w-7 h-7 text-indigo-400 drop-shadow-[0_2px_10px_rgba(99,102,241,0.5)]" />
              <Sparkles className="w-3.5 h-3.5 text-purple-300 absolute top-2 right-2 animate-pulse" />
            </div>
          </div>

          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight flex items-center justify-center gap-2">
            <span>LearnLens</span>
            <span className="bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent">AI</span>
          </h1>

          <p className="mt-1.5 text-xs sm:text-sm font-medium text-slate-300/90 tracking-wide max-w-sm mx-auto">
            &ldquo;Your Lecture. Your Questions. Verified Answers.&rdquo;
          </p>
        </div>

        {/* Registration Card */}
        <div className="relative rounded-3xl p-[1px] bg-gradient-to-b from-indigo-500/30 via-purple-500/20 to-slate-800/40 shadow-2xl shadow-black/70 backdrop-blur-xl">
          <div className="rounded-[23px] bg-[#0d1222]/90 p-6 sm:p-8 backdrop-blur-2xl">
            {/* Card Header */}
            <div className="mb-5">
              <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">Create Account</h2>
              <p className="text-slate-400 text-xs sm:text-sm mt-1">
                Join thousands of students learning smarter with AI RAG
              </p>
            </div>

            {/* Error Banner */}
            {error && (
              <div className="mb-5 p-3.5 bg-red-500/10 border border-red-500/30 rounded-xl flex items-start gap-3 text-red-400 text-xs sm:text-sm animate-in fade-in duration-200">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0 text-red-400" />
                <span className="leading-snug">{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              {/* Full Name */}
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                  Full Name
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <User className="w-4 h-4" />
                  </div>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => {
                      setFullName(e.target.value);
                      if (fieldErrors.fullName) {
                        setFieldErrors((prev) => ({ ...prev, fullName: null }));
                      }
                    }}
                    placeholder="Alex Mercer"
                    autoComplete="name"
                    disabled={loading}
                    className={`w-full pl-10 pr-4 py-2.5 bg-[#12182b] border rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none transition-all shadow-inner ${
                      fieldErrors.fullName 
                        ? 'border-red-500/70 focus:border-red-500 focus:ring-1 focus:ring-red-500/40' 
                        : 'border-slate-700/80 hover:border-slate-600 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/50'
                    }`}
                  />
                </div>
                {fieldErrors.fullName && (
                  <p className="mt-1 text-xs text-red-400 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3" />
                    {fieldErrors.fullName}
                  </p>
                )}
              </div>

              {/* Email Address */}
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                  Email Address
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Mail className="w-4 h-4" />
                  </div>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => {
                      setEmail(e.target.value);
                      if (fieldErrors.email) {
                        setFieldErrors((prev) => ({ ...prev, email: null }));
                      }
                    }}
                    placeholder="student@university.edu"
                    autoComplete="email"
                    disabled={loading}
                    className={`w-full pl-10 pr-4 py-2.5 bg-[#12182b] border rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none transition-all shadow-inner ${
                      fieldErrors.email 
                        ? 'border-red-500/70 focus:border-red-500 focus:ring-1 focus:ring-red-500/40' 
                        : 'border-slate-700/80 hover:border-slate-600 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/50'
                    }`}
                  />
                </div>
                {fieldErrors.email && (
                  <p className="mt-1 text-xs text-red-400 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3" />
                    {fieldErrors.email}
                  </p>
                )}
              </div>

              {/* Password */}
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Password
                  </label>
                  {password && (
                    <span className={`text-[11px] font-semibold ${strengthConfig.text}`}>
                      {strengthConfig.label}
                    </span>
                  )}
                </div>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Lock className="w-4 h-4" />
                  </div>
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                      if (fieldErrors.password) {
                        setFieldErrors((prev) => ({ ...prev, password: null }));
                      }
                    }}
                    placeholder="Minimum 8 characters"
                    autoComplete="new-password"
                    disabled={loading}
                    className={`w-full pl-10 pr-11 py-2.5 bg-[#12182b] border rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none transition-all shadow-inner ${
                      fieldErrors.password 
                        ? 'border-red-500/70 focus:border-red-500 focus:ring-1 focus:ring-red-500/40' 
                        : 'border-slate-700/80 hover:border-slate-600 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/50'
                    }`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 transition p-1"
                    tabIndex={-1}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>

                {/* Password Strength Indicator Bar */}
                <div className="mt-2 h-1.5 w-full bg-slate-800/80 rounded-full overflow-hidden">
                  <div className={`h-full transition-all duration-300 rounded-full ${strengthConfig.color} ${strengthConfig.width}`} />
                </div>

                {/* Micro requirement badges */}
                <div className="grid grid-cols-2 gap-x-2 gap-y-1 mt-2 text-[11px]">
                  <span className={`flex items-center gap-1 ${passwordChecks.length ? 'text-emerald-400' : 'text-slate-500'}`}>
                    {passwordChecks.length ? <Check className="w-3 h-3" /> : <X className="w-3 h-3" />}
                    8+ characters
                  </span>
                  <span className={`flex items-center gap-1 ${passwordChecks.uppercase ? 'text-emerald-400' : 'text-slate-500'}`}>
                    {passwordChecks.uppercase ? <Check className="w-3 h-3" /> : <X className="w-3 h-3" />}
                    Uppercase letter
                  </span>
                  <span className={`flex items-center gap-1 ${passwordChecks.lowercase ? 'text-emerald-400' : 'text-slate-500'}`}>
                    {passwordChecks.lowercase ? <Check className="w-3 h-3" /> : <X className="w-3 h-3" />}
                    Lowercase letter
                  </span>
                  <span className={`flex items-center gap-1 ${passwordChecks.number ? 'text-emerald-400' : 'text-slate-500'}`}>
                    {passwordChecks.number ? <Check className="w-3 h-3" /> : <X className="w-3 h-3" />}
                    Numeric digit
                  </span>
                </div>

                {fieldErrors.password && (
                  <p className="mt-1.5 text-xs text-red-400 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3" />
                    {fieldErrors.password}
                  </p>
                )}
              </div>

              {/* Confirm Password */}
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                  Confirm Password
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <ShieldCheck className="w-4 h-4" />
                  </div>
                  <input
                    type={showConfirmPassword ? 'text' : 'password'}
                    value={confirmPassword}
                    onChange={(e) => {
                      setConfirmPassword(e.target.value);
                      if (fieldErrors.confirmPassword) {
                        setFieldErrors((prev) => ({ ...prev, confirmPassword: null }));
                      }
                    }}
                    placeholder="Re-enter your password"
                    autoComplete="new-password"
                    disabled={loading}
                    className={`w-full pl-10 pr-11 py-2.5 bg-[#12182b] border rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none transition-all shadow-inner ${
                      fieldErrors.confirmPassword 
                        ? 'border-red-500/70 focus:border-red-500 focus:ring-1 focus:ring-red-500/40' 
                        : 'border-slate-700/80 hover:border-slate-600 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/50'
                    }`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                    className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 transition p-1"
                    tabIndex={-1}
                    aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
                  >
                    {showConfirmPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                {fieldErrors.confirmPassword && (
                  <p className="mt-1 text-xs text-red-400 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3" />
                    {fieldErrors.confirmPassword}
                  </p>
                )}
              </div>

              {/* Terms and Conditions Checkbox */}
              <div className="pt-1">
                <label className="flex items-start gap-2.5 cursor-pointer group text-xs text-slate-400 hover:text-slate-300 transition">
                  <input
                    type="checkbox"
                    checked={agreeTerms}
                    onChange={(e) => {
                      setAgreeTerms(e.target.checked);
                      if (fieldErrors.agreeTerms) {
                        setFieldErrors((prev) => ({ ...prev, agreeTerms: null }));
                      }
                    }}
                    className="w-4 h-4 mt-0.5 rounded bg-[#12182b] border-slate-700 text-indigo-600 focus:ring-indigo-500/40 focus:ring-offset-0 focus:ring-1 cursor-pointer accent-indigo-600 shrink-0"
                  />
                  <span className="leading-relaxed">
                    I agree to the{' '}
                    <button
                      type="button"
                      onClick={() => setShowTermsModal(true)}
                      className="text-indigo-400 hover:text-indigo-300 underline font-medium cursor-pointer"
                    >
                      Terms of Service
                    </button>{' '}
                    and Privacy Policy for educational video RAG.
                  </span>
                </label>
                {fieldErrors.agreeTerms && (
                  <p className="mt-1 text-xs text-red-400 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3" />
                    {fieldErrors.agreeTerms}
                  </p>
                )}
              </div>

              {/* Create Account Button */}
              <button
                type="submit"
                disabled={loading}
                className="w-full relative group overflow-hidden py-3 px-4 rounded-xl font-semibold text-sm text-white shadow-lg shadow-indigo-600/30 transition-all duration-200 disabled:opacity-60 disabled:cursor-not-allowed mt-2 cursor-pointer bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:via-indigo-500 hover:to-purple-500 active:scale-[0.99]"
              >
                <div className="flex items-center justify-center gap-2 relative z-10">
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin text-white" />
                      <span>Creating Account…</span>
                    </>
                  ) : (
                    <>
                      <span>Create Free Account</span>
                      <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform duration-200" />
                    </>
                  )}
                </div>
              </button>
            </form>

            {/* Divider */}
            <div className="relative my-5 text-center">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-slate-800" />
              </div>
              <span className="relative px-3 text-[11px] font-semibold tracking-wider uppercase text-slate-500 bg-[#0d1222]">
                Already registered?
              </span>
            </div>

            {/* Link to existing Login page */}
            <div className="text-center">
              <button
                type="button"
                onClick={() => onNavigate && onNavigate('login')}
                className="w-full py-2.5 px-4 bg-slate-800/40 hover:bg-slate-800/70 border border-slate-700/60 hover:border-slate-600 rounded-xl text-xs sm:text-sm font-medium text-slate-200 transition duration-150 flex items-center justify-center gap-2 cursor-pointer"
              >
                <span>Sign In to Existing Account</span>
              </button>
            </div>
          </div>
        </div>

        {/* Footer */}
        <p className="text-center text-[11px] text-slate-500 mt-5 tracking-wide">
          Protected with PBKDF2-HMAC-SHA256 &bull; Strict zero-leakage security
        </p>
      </div>

      {/* ─── Terms and Conditions Modal ─── */}
      {showTermsModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="bg-[#0f1424] border border-slate-700/80 rounded-2xl p-6 w-full max-w-md shadow-2xl relative text-slate-200">
            <button
              onClick={() => setShowTermsModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
              aria-label="Close"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 mb-4">
              <div className="w-9 h-9 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
                <FileText className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-white text-base">Terms & Conditions</h3>
            </div>

            <div className="text-xs text-slate-400 space-y-3 max-h-60 overflow-y-auto pr-2 leading-relaxed">
              <p>
                <strong>1. Educational Use Only:</strong> LearnLens AI is an academic assistant designed for processing educational lecture videos, indexing transcripts, and assisting learning via RAG synthesis.
              </p>
              <p>
                <strong>2. Data Privacy:</strong> Video files and extracted lecture audio remain localized or are securely piped to cloud AI for analysis strictly according to your session limits.
              </p>
              <p>
                <strong>3. Grounded AI:</strong> AI responses cite lecture timestamps. Students should verify citations against primary lecture recordings before academic examinations.
              </p>
              <p>
                <strong>4. Account Security:</strong> Passwords are cryptographic hashes (PBKDF2-SHA256). You are responsible for safeguarding your credentials.
              </p>
            </div>

            <button
              type="button"
              onClick={() => {
                setAgreeTerms(true);
                setShowTermsModal(false);
                if (fieldErrors.agreeTerms) {
                  setFieldErrors((prev) => ({ ...prev, agreeTerms: null }));
                }
              }}
              className="w-full mt-4 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition shadow-md shadow-indigo-600/30"
            >
              I Understand & Agree
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
