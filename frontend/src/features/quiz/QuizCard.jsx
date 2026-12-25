import React, { useState, useEffect } from 'react';
import {
  Trophy,
  ArrowRight,
  Check,
  X,
  Sparkles,
  Loader2,
  RotateCw,
  ChevronLeft,
  ChevronRight,
  HelpCircle,
  Award
} from 'lucide-react';
import {
  fetchVideoQuizzes,
  generateQuizzes,
  submitQuizAnswers,
  subscribeToDataChanges
} from '../../services/api';

export default function QuizCard({ videoId, onViewAll }) {
  const [quizzes, setQuizzes] = useState([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [selectedAnswers, setSelectedAnswers] = useState({});
  const [submissionResult, setSubmissionResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  // Load quizzes when videoId changes
  useEffect(() => {
    if (!videoId) return;
    let cancelled = false;

    const load = async () => {
      setLoading(true);
      setError(null);
      setSubmissionResult(null);
      setSelectedAnswers({});
      setCurrentIndex(0);
      try {
        const data = await fetchVideoQuizzes(videoId);
        if (!cancelled) setQuizzes(data || []);
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    const unsubscribe = subscribeToDataChanges('quizzes', load);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [videoId]);

  const handleGenerate = async () => {
    if (!videoId || generating) return;
    setGenerating(true);
    setError(null);
    setSubmissionResult(null);
    setSelectedAnswers({});
    setCurrentIndex(0);
    try {
      const data = await generateQuizzes(videoId, 5);
      setQuizzes(data || []);
    } catch (err) {
      setError(err.message || 'Failed to generate quiz questions');
    } finally {
      setGenerating(false);
    }
  };

  const handleSelectOption = (quizId, optId) => {
    if (submissionResult) return; // Prevent changing after submission
    setSelectedAnswers((prev) => ({
      ...prev,
      [quizId]: optId
    }));
  };

  const handleSubmit = async () => {
    if (!videoId || submitting || quizzes.length === 0) return;
    setSubmitting(true);
    setError(null);
    try {
      // Build answers array
      const answersPayload = quizzes.map((q) => ({
        quiz_id: q.id,
        selected_option: selectedAnswers[q.id] || ''
      }));
      const res = await submitQuizAnswers(videoId, answersPayload);
      setSubmissionResult(res);
    } catch (err) {
      setError(err.message || 'Failed to submit quiz');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRetake = () => {
    setSelectedAnswers({});
    setSubmissionResult(null);
    setCurrentIndex(0);
  };

  const currentQ = quizzes[currentIndex];
  const evalForCurrent = submissionResult?.results?.find((r) => r.quiz_id === currentQ?.id);

  // Normalize options array
  let currentOptions = [];
  if (currentQ?.options) {
    if (Array.isArray(currentQ.options)) {
      currentOptions = currentQ.options;
    } else if (typeof currentQ.options === 'string') {
      try {
        currentOptions = JSON.parse(currentQ.options);
      } catch {}
    }
  }

  const selectedAnswerId = String(
    evalForCurrent?.selected_option ?? selectedAnswers[currentQ?.id] ?? ''
  ).trim().toUpperCase();
  const correctAnswerId = String(
    evalForCurrent?.correct_answer ?? currentQ?.correct_answer ?? ''
  ).trim().toUpperCase();
  const selectedOption = currentOptions.find(
    (option) => String(option.id).trim().toUpperCase() === selectedAnswerId
  );
  const correctOption = currentOptions.find(
    (option) => String(option.id).trim().toUpperCase() === correctAnswerId
  );

  const answeredCount = Object.keys(selectedAnswers).filter((k) => selectedAnswers[k]).length;

  return (
    <div className="bg-white dark:bg-[#121827] border border-[#E2E8F0] dark:border-slate-800/80 rounded-2xl p-4 shadow-sm dark:shadow-lg flex flex-col justify-between h-full min-h-[280px]">
      {/* Header */}
      <div>
        <div className="flex items-center justify-between pb-3 border-b border-[#E2E8F0] dark:border-slate-800/80">
          <div className="flex items-center gap-2">
            <div className="text-[#D97706] dark:text-amber-400">
              <Trophy className="w-4 h-4" />
            </div>
            <h3 className="font-semibold text-[#172033] dark:text-white text-sm tracking-wide">Quiz Generator</h3>
            {quizzes.length > 0 && (
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-[#FFFBEB] dark:bg-amber-500/20 text-[#B45309] dark:text-amber-400 font-mono">
                {quizzes.length} MCQs
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            {quizzes.length > 0 && (
              <button
                type="button"
                onClick={handleGenerate}
                disabled={generating}
                title="Generate fresh questions"
                className="p-1 rounded-lg hover:bg-[#F1F5F9] dark:hover:bg-slate-800 text-[#64748B] dark:text-slate-400 hover:text-[#172033] dark:hover:text-white transition"
              >
                {generating ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <RotateCw className="w-3.5 h-3.5" />
                )}
              </button>
            )}

            <button
              type="button"
              onClick={onViewAll}
              className="text-xs font-semibold text-[#2563EB] dark:text-indigo-400 hover:text-blue-700 dark:hover:text-indigo-300 inline-flex items-center gap-1 transition cursor-pointer"
            >
              <span>Start Quiz</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-2.5 p-2 bg-red-500/10 border border-red-500/30 rounded-xl text-[11px] text-red-400">
            {error}
          </div>
        )}

        {/* Loading state */}
        {loading ? (
          <div className="py-8 flex items-center justify-center text-slate-500 text-xs">
            <Loader2 className="w-4 h-4 animate-spin mr-2" />
            Loading quiz questions...
          </div>
        ) : quizzes.length === 0 ? (
          /* Empty state */
          <div className="py-5 space-y-3">
            <p className="text-xs text-slate-400 leading-relaxed">
              Test your understanding with AI-generated quizzes from this lecture:
            </p>
            <ul className="grid grid-cols-2 gap-1.5 text-[11px] text-slate-300">
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-amber-400 shrink-0" />
                Multiple-choice questions
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-orange-400 shrink-0" />
                Four options per question
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 shrink-0" />
                Correct answer explanations
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 shrink-0" />
                Lecture-based questions
              </li>
            </ul>
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating || !videoId}
              className="w-full inline-flex items-center justify-center gap-2 px-3.5 py-2 bg-gradient-to-r from-amber-600 via-orange-600 to-red-600 hover:from-amber-500 hover:to-red-500 text-white text-xs font-semibold rounded-xl shadow-md shadow-amber-600/30 transition disabled:opacity-50 cursor-pointer"
            >
              {generating ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Creating Quiz...
                </>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5" />
                  Create Quiz
                </>
              )}
            </button>
          </div>
        ) : (
          /* Active Question Carousel */
          <div className="mt-2.5">
            {/* Availability & Date Bar */}
            <div className="flex items-center justify-between text-[11px] mb-2 px-0.5">
              <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                Quiz available ({quizzes.length} questions)
              </span>
              {quizzes[0]?.created_at && (
                <span className="text-slate-500">
                  {new Date(quizzes[0].created_at).toLocaleDateString()}
                </span>
              )}
            </div>
            {/* Stepper bar */}
            <div className="flex items-center justify-between text-[11px] text-slate-400 mb-2">
              <div className="flex items-center gap-1.5">
                <span className="font-medium text-slate-300">
                  Question {currentIndex + 1} of {quizzes.length}
                </span>
                {currentQ.question_type && (
                  <span className="px-1.5 py-0.5 rounded text-[9px] uppercase font-semibold tracking-wider bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                    {currentQ.question_type.replace('_', ' ')}
                  </span>
                )}
                {currentQ.timestamp && (
                  <span className="text-[10px] text-slate-500 font-mono">
                    [{currentQ.timestamp}]
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setCurrentIndex((idx) => Math.max(0, idx - 1))}
                  disabled={currentIndex === 0}
                  className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 text-slate-300"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setCurrentIndex((idx) => Math.min(quizzes.length - 1, idx + 1))}
                  disabled={currentIndex === quizzes.length - 1}
                  className="p-1 rounded hover:bg-slate-800 disabled:opacity-30 text-slate-300"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
            <div className="mb-2 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <div
                className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300"
                style={{ width: `${(answeredCount / quizzes.length) * 100}%` }}
                role="progressbar"
                aria-valuemin="0"
                aria-valuemax={quizzes.length}
                aria-valuenow={answeredCount}
                aria-label={`${answeredCount} of ${quizzes.length} questions answered`}
              />
            </div>

            {/* Score Banner when submitted */}
            {submissionResult && (
              <div
                className={`mb-3 p-2.5 rounded-xl border flex items-center justify-between ${
                  submissionResult.percentage >= 70
                    ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                    : 'bg-amber-500/10 border-amber-500/30 text-amber-300'
                }`}
              >
                <div className="flex items-center gap-2">
                  <Award className="w-4 h-4 shrink-0" />
                  <div>
                    <p className="text-xs font-bold leading-tight">
                      Score: {submissionResult.score} / {submissionResult.total} (
                      {submissionResult.percentage}%)
                    </p>
                    <p className="text-[10px] opacity-80">
                      {submissionResult.percentage >= 70
                        ? 'Excellent mastery of the lecture!'
                        : 'Review the lecture explanations below.'}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleRetake}
                  className="text-[10px] font-semibold underline px-2 py-1 rounded hover:bg-white/10 transition"
                >
                  Retake
                </button>
              </div>
            )}

            {/* Question Text */}
            <p className="text-xs font-semibold text-[#172033] dark:text-slate-100 mb-2 leading-relaxed">
              {currentQ.question}
            </p>

            {/* 4 Options */}
            <div className="space-y-1.5">
              {currentOptions.map((opt) => {
                const optId = opt.id;
                const isSelected =
                  String(optId).trim().toUpperCase() === selectedAnswerId;
                const isCorrectAnswer = String(optId).trim().toUpperCase() === correctAnswerId;
                let optionState = 'default';
                let badgeStyle = 'quiz-option-badge';
                let iconEl = null;

                if (submissionResult) {
                  if (isCorrectAnswer) {
                    optionState = 'correct';
                    badgeStyle = 'quiz-option-badge quiz-option-badge-correct';
                    iconEl = <Check className="w-3.5 h-3.5 text-[#059669] dark:text-emerald-400 shrink-0" />;
                  } else if (isSelected && !isCorrectAnswer) {
                    optionState = 'incorrect';
                    badgeStyle = 'quiz-option-badge quiz-option-badge-incorrect';
                    iconEl = <X className="w-3.5 h-3.5 text-[#DC2626] dark:text-red-400 shrink-0" />;
                  } else {
                    optionState = 'disabled';
                  }
                } else if (isSelected) {
                  optionState = 'selected';
                  badgeStyle = 'quiz-option-badge quiz-option-badge-selected';
                  iconEl = <Check className="w-3.5 h-3.5 text-[#2563EB] dark:text-indigo-400 shrink-0" />;
                }

                return (
                  <button
                    key={optId}
                    type="button"
                    onClick={() => handleSelectOption(currentQ.id, optId)}
                    disabled={Boolean(submissionResult)}
                    className={`quiz-answer-option quiz-answer-option-${optionState} w-full text-left px-2.5 py-1.5 rounded-xl text-xs flex items-center justify-between border transition-all min-h-[44px]`}
                    aria-pressed={isSelected}
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className={`w-5 h-5 rounded-md flex items-center justify-center font-bold text-[10px] shrink-0 ${badgeStyle}`}
                      >
                        {optId}
                      </span>
                      <span className="text-[11px] leading-snug">{opt.text}</span>
                    </div>
                    {iconEl}
                  </button>
                );
              })}
            </div>

            {evalForCurrent && (
              <div className="mt-2.5 space-y-1.5 text-[11px]">
                <p className="text-slate-700 dark:text-slate-300">
                  <span className="font-semibold">Your answer: </span>
                  {selectedAnswerId
                    ? `${selectedAnswerId}${selectedOption?.text ? `. ${selectedOption.text}` : ''}`
                    : 'Not answered'}
                </p>
                <p className="text-emerald-700 dark:text-emerald-300">
                  <span className="font-semibold">Correct answer: </span>
                  {correctAnswerId
                    ? `${correctAnswerId}${correctOption?.text ? `. ${correctOption.text}` : ''}`
                    : 'Unavailable'}
                </p>
              </div>
            )}

            {/* Explanation box after submission */}
            {submissionResult && currentQ.explanation && (
              <div className="mt-2.5 p-2 bg-slate-900/90 border border-slate-800 rounded-xl text-[11px] text-slate-300">
                <span className="font-semibold text-indigo-400 block mb-0.5">
                  Lecture Grounding & Explanation:
                </span>
                <p className="leading-relaxed text-slate-400">{currentQ.explanation}</p>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Footer Submit / Check Answer Button */}
      {quizzes.length > 0 && (
        <div className="mt-3.5 pt-2 border-t border-slate-800/80 flex items-center gap-2">
          {!submissionResult ? (
            <button
              type="button"
              onClick={handleSubmit}
              disabled={submitting || answeredCount === 0}
              className="w-full py-2 bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 text-white text-xs font-semibold rounded-xl shadow-md shadow-indigo-600/30 transition disabled:opacity-50 flex items-center justify-center gap-1.5"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Evaluating Answers...
                </>
              ) : (
                <>
                  <span>Submit Quiz</span>
                  <span className="text-[10px] opacity-80">
                    ({answeredCount}/{quizzes.length} answered)
                  </span>
                </>
              )}
            </button>
          ) : (
            <div className="w-full flex items-center gap-2">
              <button
                type="button"
                onClick={handleRetake}
                className="flex-1 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium rounded-xl transition"
              >
                Retake Quiz
              </button>
              <button
                type="button"
                onClick={handleGenerate}
                disabled={generating}
                className="flex-1 py-1.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 text-white text-xs font-semibold rounded-xl transition flex items-center justify-center gap-1"
              >
                {generating ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
                New Quiz
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
