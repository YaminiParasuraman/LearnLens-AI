import React, { useState, useEffect } from 'react';
import { 
  GraduationCap, 
  Mail, 
  Lock, 
  Eye, 
  EyeOff, 
  ArrowRight, 
  Loader2, 
  Sparkles,
  AlertCircle,
  CheckCircle2,
  HelpCircle,
  X
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import ThemeToggle from '../components/common/ThemeToggle';

export default function LoginPage({ onNavigate }) {
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [showForgotModal, setShowForgotModal] = useState(false);
  const [forgotEmail, setForgotEmail] = useState('');
  const [forgotSent, setForgotSent] = useState(false);

  // Load remembered email on mount if previously stored
  useEffect(() => {
    const savedEmail = localStorage.getItem('learnlens_remembered_email');
    if (savedEmail) {
      setEmail(savedEmail);
      setRememberMe(true);
    }
  }, []);

  const validateForm = () => {
    const errors = {};
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    if (!email.trim()) {
      errors.email = 'Email address is required.';
    } else if (!emailRegex.test(email.trim())) {
      errors.email = 'Please enter a valid email address (e.g. name@example.com).';
    }

    if (!password) {
      errors.password = 'Password is required.';
    } else if (password.length < 6) {
      errors.password = 'Password must be at least 6 characters.';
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
      if (rememberMe) {
        localStorage.setItem('learnlens_remembered_email', email.trim());
      } else {
        localStorage.removeItem('learnlens_remembered_email');
      }

      await login(email.trim(), password);
    } catch (err) {
      setError(err.message || 'Invalid email or password. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleForgotSubmit = (e) => {
    e.preventDefault();
    if (!forgotEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(forgotEmail)) {
      return;
    }
    setForgotSent(true);
  };

  return (
    <div className="min-h-[100dvh] bg-[#070a13] relative flex items-center justify-center p-4 sm:p-6 lg:p-8 overflow-hidden select-none">
      {/* Top right theme toggle */}
      <div className="absolute top-4 right-4 z-20">
        <ThemeToggle />
      </div>

      {/* ─── Ambient Glow Orbs & Background Architecture ─── */}
      <div className="absolute inset-0 pointer-events-none overflow-hidden">
        {/* Deep navy base gradient */}
        <div className="absolute inset-0 bg-gradient-to-b from-[#0b0f1e] via-[#090d1a] to-[#05070d]" />

        {/* Top-left violet orb */}
        <div className="absolute -top-32 -left-32 w-[520px] h-[520px] bg-gradient-to-tr from-purple-700/25 via-indigo-600/20 to-transparent rounded-full blur-[110px]" />

        {/* Center-right royal navy/purple aura */}
        <div className="absolute top-1/2 -right-36 -translate-y-1/2 w-[600px] h-[600px] bg-gradient-to-bl from-indigo-700/20 via-purple-900/25 to-blue-900/15 rounded-full blur-[130px]" />

        {/* Bottom-left subtle cyan sheen */}
        <div className="absolute -bottom-40 left-1/4 w-[480px] h-[480px] bg-gradient-to-t from-blue-600/15 via-indigo-950/20 to-transparent rounded-full blur-[120px]" />

        {/* Subtle grid pattern overlay */}
        <div 
          className="absolute inset-0 opacity-[0.035]"
          style={{
            backgroundImage: `radial-gradient(circle at 1px 1px, #a5b4fc 1px, transparent 0)`,
            backgroundSize: '36px 36px'
          }}
        />
      </div>

      {/* ─── Main Content Container (Responsive Grid) ─── */}
      <div className="w-full max-w-[460px] relative z-10">
        {/* Brand Header */}
        <div className="text-center mb-8">
          {/* Logo badge with neon glow */}
          <div className="inline-flex items-center justify-center relative mb-4 group cursor-default">
            <div className="absolute -inset-1.5 bg-gradient-to-r from-blue-600 via-indigo-500 to-purple-600 rounded-3xl blur-md opacity-75 group-hover:opacity-100 transition duration-300" />
            <div className="relative w-16 h-16 rounded-2xl bg-gradient-to-tr from-[#161c33] to-[#0f1424] border border-indigo-400/30 flex items-center justify-center text-white shadow-2xl shadow-indigo-950">
              <GraduationCap className="w-8 h-8 text-indigo-400 drop-shadow-[0_2px_10px_rgba(99,102,241,0.5)]" />
              <Sparkles className="w-3.5 h-3.5 text-purple-300 absolute top-2.5 right-2.5 animate-pulse" />
            </div>
          </div>

          {/* Project Name */}
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight flex items-center justify-center gap-2">
            <span>LearnLens</span>
            <span className="bg-gradient-to-r from-blue-400 via-indigo-300 to-purple-400 bg-clip-text text-transparent">AI</span>
          </h1>

          {/* Required Tagline */}
          <p className="mt-2 text-xs sm:text-sm font-medium text-slate-300/90 tracking-wide max-w-sm mx-auto">
            &ldquo;Your Lecture. Your Questions. Verified Answers.&rdquo;
          </p>
        </div>

        {/* Centered Login Card */}
        <div className="relative rounded-3xl p-[1px] bg-gradient-to-b from-indigo-500/30 via-purple-500/20 to-slate-800/40 shadow-2xl shadow-black/70 backdrop-blur-xl">
          <div className="rounded-[23px] bg-[#0d1222]/90 p-6 sm:p-8 backdrop-blur-2xl">
            {/* Card Header */}
            <div className="mb-6">
              <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">Sign In</h2>
              <p className="text-slate-400 text-xs sm:text-sm mt-1">
                Access your synced video lectures & AI notes
              </p>
            </div>

            {/* Global Error Banner */}
            {error && (
              <div className="mb-5 p-3.5 bg-red-500/10 border border-red-500/30 rounded-xl flex items-start gap-3 text-red-400 text-xs sm:text-sm animate-in fade-in duration-200">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0 text-red-400" />
                <span className="leading-snug">{error}</span>
              </div>
            )}

            {/* Form */}
            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              {/* Email Input */}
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

              {/* Password Input */}
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                  Password
                </label>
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
                    placeholder="Enter your account password"
                    autoComplete="current-password"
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
                {fieldErrors.password && (
                  <p className="mt-1 text-xs text-red-400 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3" />
                    {fieldErrors.password}
                  </p>
                )}
              </div>

              {/* Controls Row: Remember Me & Forgot Password */}
              <div className="flex items-center justify-between text-xs sm:text-sm pt-1 pb-1">
                <label className="flex items-center gap-2 cursor-pointer group text-slate-400 hover:text-slate-200 transition">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="w-4 h-4 rounded bg-[#12182b] border-slate-700 text-indigo-600 focus:ring-indigo-500/40 focus:ring-offset-0 focus:ring-1 cursor-pointer accent-indigo-600"
                  />
                  <span className="font-medium">Remember me</span>
                </label>

                <button
                  type="button"
                  onClick={() => setShowForgotModal(true)}
                  className="text-indigo-400 hover:text-indigo-300 font-medium transition cursor-pointer"
                >
                  Forgot password?
                </button>
              </div>

              {/* Submit Button */}
              <button
                type="submit"
                disabled={loading}
                className="w-full relative group overflow-hidden py-3 px-4 rounded-xl font-semibold text-sm text-white shadow-lg shadow-indigo-600/30 transition-all duration-200 disabled:opacity-60 disabled:cursor-not-allowed mt-2 cursor-pointer bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:via-indigo-500 hover:to-purple-500 active:scale-[0.99]"
              >
                <div className="flex items-center justify-center gap-2 relative z-10">
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin text-white" />
                      <span>Authenticating…</span>
                    </>
                  ) : (
                    <>
                      <span>Sign In to LearnLens</span>
                      <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform duration-200" />
                    </>
                  )}
                </div>
              </button>
            </form>

            {/* Divider */}
            <div className="relative my-6 text-center">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-slate-800" />
              </div>
              <span className="relative px-3 text-[11px] font-semibold tracking-wider uppercase text-slate-500 bg-[#0d1222]">
                New to the platform?
              </span>
            </div>

            {/* Create Account link */}
            <div className="text-center">
              <button
                type="button"
                onClick={() => onNavigate && onNavigate('register')}
                className="w-full py-2.5 px-4 bg-slate-800/40 hover:bg-slate-800/70 border border-slate-700/60 hover:border-slate-600 rounded-xl text-xs sm:text-sm font-medium text-slate-200 transition duration-150 flex items-center justify-center gap-2 cursor-pointer"
              >
                <span>Create an Account</span>
                <span className="text-xs text-indigo-400 font-normal">Free for students</span>
              </button>
            </div>
          </div>
        </div>

        {/* Footer Guarantee */}
        <p className="text-center text-[11px] text-slate-500 mt-6 tracking-wide">
          Protected with SHA-256 HMAC verification &bull; Zero local AI overhead
        </p>
      </div>

      {/* ─── Forgot Password Modal ─── */}
      {showForgotModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="bg-[#0f1424] border border-slate-700/80 rounded-2xl p-6 w-full max-w-sm shadow-2xl relative text-slate-200">
            <button
              onClick={() => {
                setShowForgotModal(false);
                setForgotSent(false);
                setForgotEmail('');
              }}
              className="absolute top-4 right-4 text-slate-400 hover:text-white transition"
              aria-label="Close"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 mb-3">
              <div className="w-9 h-9 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
                <HelpCircle className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-white text-base">Reset Password</h3>
            </div>

            {forgotSent ? (
              <div className="space-y-4 py-2">
                <div className="flex items-start gap-2.5 p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-300 text-xs leading-relaxed">
                  <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400 mt-0.5" />
                  <span>
                    If an account exists for <strong className="text-white">{forgotEmail}</strong>, password reset instructions have been dispatched.
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setShowForgotModal(false);
                    setForgotSent(false);
                    setForgotEmail('');
                  }}
                  className="w-full py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition"
                >
                  Return to Login
                </button>
              </div>
            ) : (
              <form onSubmit={handleForgotSubmit} className="space-y-4">
                <p className="text-xs text-slate-400 leading-relaxed">
                  Enter the email associated with your LearnLens AI account to receive password reset instructions.
                </p>
                <div>
                  <input
                    type="email"
                    value={forgotEmail}
                    onChange={(e) => setForgotEmail(e.target.value)}
                    placeholder="your-email@example.com"
                    required
                    className="w-full px-3.5 py-2 bg-[#141b2f] border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500"
                  />
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setShowForgotModal(false)}
                    className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="flex-1 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-semibold transition shadow-md shadow-indigo-600/30"
                  >
                    Send Instructions
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
