import React, { useState, useEffect, useRef } from 'react';
import {
  Trophy,
  ArrowLeft,
  Sparkles,
  Loader2,
  Check,
  X,
  RotateCw,
  Award,
  HelpCircle,
  CheckCircle2,
  AlertCircle
} from 'lucide-react';
import {
  fetchVideos,
  fetchVideoQuizzes,
  generateQuizzes,
  submitQuizAnswers,
  subscribeToDataChanges
} from '../services/api';

export default function QuizPage({ onSelectTab }) {
  const [videos, setVideos] = useState([]);
  const [selectedVideoId, setSelectedVideoId] = useState(null);
  const [quizzes, setQuizzes] = useState([]);
  const [selectedAnswers, setSelectedAnswers] = useState({});
  const [submissionResult, setSubmissionResult] = useState(null);
  const [loadingVideos, setLoadingVideos] = useState(true);
  const [loadingQuizzes, setLoadingQuizzes] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const topRef = useRef(null);

  // Load videos
  useEffect(() => {
    let cancelled = false;
    const loadVideos = async () => {
      try {
        const result = await fetchVideos();
        if (cancelled) return;
        const list = Array.isArray(result) ? result : [];
        setVideos(list);
        setSelectedVideoId((current) =>
          list.find((video) => Number(video.id) === Number(current))?.id ||
          list.find((video) => video.status === 'Completed')?.id ||
          list[0]?.id ||
          null
        );
      } catch (err) {
        if (!cancelled) setError('Failed to load videos');
      } finally {
        if (!cancelled) setLoadingVideos(false);
      }
    };
    loadVideos();
    const unsubscribe = subscribeToDataChanges('videos', loadVideos);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  // Load quizzes when selected video changes
  useEffect(() => {
    if (!selectedVideoId) return;
    let cancelled = false;
    const load = async () => {
      setLoadingQuizzes(true);
      setError(null);
      setSubmissionResult(null);
      setSelectedAnswers({});
      try {
        const data = await fetchVideoQuizzes(selectedVideoId);
        if (!cancelled) setQuizzes(data || []);
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoadingQuizzes(false);
      }
    };
    load();
    const unsubscribe = subscribeToDataChanges('quizzes', load);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [selectedVideoId]);

  const handleGenerate = async () => {
    if (!selectedVideoId || generating) return;
    setGenerating(true);
    setError(null);
    setSubmissionResult(null);
    setSelectedAnswers({});
    try {
      const data = await generateQuizzes(selectedVideoId, 5);
      setQuizzes(data || []);
    } catch (err) {
      setError(err.message || 'Failed to generate quiz');
    } finally {
      setGenerating(false);
    }
  };

  const handleSelectOption = (quizId, optId) => {
    if (submissionResult) return;
    setSelectedAnswers((prev) => ({
      ...prev,
      [quizId]: optId
    }));
  };

  const handleSubmit = async () => {
    if (!selectedVideoId || submitting || quizzes.length === 0) return;
    setSubmitting(true);
    setError(null);
    try {
      const answersPayload = quizzes.map((q) => ({
        quiz_id: q.id,
        selected_option: selectedAnswers[q.id] || ''
      }));
      const res = await submitQuizAnswers(selectedVideoId, answersPayload);
      setSubmissionResult(res);
      topRef.current?.scrollIntoView({ behavior: 'smooth' });
    } catch (err) {
      setError(err.message || 'Failed to submit quiz');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRetake = () => {
    setSelectedAnswers({});
    setSubmissionResult(null);
    topRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  const selectedVideo = videos.find((v) => v.id === selectedVideoId);
  const answeredCount = Object.keys(selectedAnswers).filter((k) => selectedAnswers[k]).length;

  return (
    <div ref={topRef} className="p-3.5 sm:p-4 md:p-6 max-w-[1200px] mx-auto space-y-5 md:space-y-6">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-[#121827] border border-slate-800/80 rounded-2xl p-4 sm:p-5 shadow-lg">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => onSelectTab && onSelectTab('dashboard')}
            className="p-2 rounded-xl bg-slate-800/80 hover:bg-slate-700 text-slate-300 transition"
            title="Back to Dashboard"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-500 animate-pulse" />
              <h2 className="text-lg font-bold text-white tracking-wide">Lecture Quiz Generator</h2>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Test your understanding with AI-generated questions grounded in your lecture.
            </p>
          </div>
        </div>

        {/* Video selector and Generate Button */}
        <div className="flex flex-wrap items-center gap-2.5">
          {videos.length > 0 && (
            <select
              value={selectedVideoId || ''}
              onChange={(e) => setSelectedVideoId(Number(e.target.value))}
              className="bg-[#151c30] border border-slate-700 text-slate-200 text-xs rounded-xl px-3 py-2 outline-none focus:border-indigo-500 max-w-full"
            >
              {videos.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.title} ({v.status})
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating || !selectedVideoId}
            className="h-9 px-3.5 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold rounded-xl shadow-sm transition disabled:opacity-50 inline-flex items-center gap-1.5 cursor-pointer"
          >
            {generating ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                Generating MCQs...
              </>
            ) : (
              <>
                <Sparkles className="w-3.5 h-3.5" />
                {quizzes.length > 0 ? 'Generate Fresh Quiz' : 'Create Quiz'}
              </>
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 bg-red-500/10 border border-red-500/30 rounded-xl text-xs text-red-400">
          {error}
        </div>
      )}

      {/* Score Summary Card after submission */}
      {submissionResult && (
        <div
          className={`p-5 rounded-2xl border shadow-xl flex flex-col md:flex-row items-center justify-between gap-4 ${
            submissionResult.percentage >= 70
              ? 'bg-emerald-950/30 border-emerald-500/40 text-emerald-200'
              : 'bg-amber-950/30 border-amber-500/40 text-amber-200'
          }`}
        >
          <div className="flex items-center gap-4">
            <div
              className={`w-14 h-14 rounded-2xl flex items-center justify-center text-white shrink-0 shadow-lg ${
                submissionResult.percentage >= 70
                  ? 'bg-gradient-to-tr from-emerald-600 to-teal-500 shadow-emerald-500/30'
                  : 'bg-gradient-to-tr from-amber-600 to-orange-500 shadow-amber-500/30'
              }`}
            >
              <Award className="w-8 h-8" />
            </div>
            <div>
              <h3 className="text-xl font-bold text-white">
                Final Score: {submissionResult.score} / {submissionResult.total} (
                {submissionResult.percentage}%)
              </h3>
              <p className="text-xs text-slate-300 mt-1">
                {submissionResult.percentage === 100
                  ? '🎉 Perfect score! You have completely mastered this lecture material.'
                  : submissionResult.percentage >= 70
                  ? '👏 Great job! Review the questions below to see detailed explanations.'
                  : '💡 Keep studying! Check the explanations below citing the exact lecture moments.'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={handleRetake}
              className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold rounded-xl border border-slate-700 transition"
            >
              Retake Quiz
            </button>
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating}
              className="px-4 py-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 text-white text-xs font-semibold rounded-xl transition inline-flex items-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5" />
              New Questions
            </button>
          </div>
        </div>
      )}

      {/* Main Quizzes List */}
      {loadingQuizzes ? (
        <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-16 flex flex-col items-center justify-center text-slate-400">
          <Loader2 className="w-8 h-8 animate-spin text-amber-500 mb-3" />
          <p className="text-sm">Loading quiz questions...</p>
        </div>
      ) : quizzes.length === 0 ? (
        <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-16 text-center">
          <Trophy className="w-12 h-12 text-slate-600 mx-auto mb-4" />
          <h3 className="text-base font-semibold text-white mb-1">
            No Quiz Questions Created for {selectedVideo?.title || 'this video'}
          </h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto mb-6">
            Generate multiple-choice questions with 4 options each, correct answers, and grounding explanations.
          </p>
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating || !selectedVideoId}
            className="px-5 py-2.5 bg-gradient-to-r from-amber-600 via-orange-600 to-red-600 hover:from-amber-500 hover:to-red-500 text-white text-xs font-semibold rounded-xl shadow-lg shadow-amber-600/30 transition disabled:opacity-50 inline-flex items-center gap-2"
          >
            {generating ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Generating MCQs from Lecture...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Generate Lecture Quiz
              </>
            )}
          </button>
        </div>
      ) : (
        <div className="space-y-5">
          {/* Quiz Overview Bar */}
          <div className="bg-[#121827] border border-slate-800/80 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-3 text-slate-300">
              <span className="font-semibold text-white">{quizzes.length} Questions</span>
              {selectedVideo?.title && (
                <span className="text-slate-400 truncate max-w-xs">&bull; {selectedVideo.title}</span>
              )}
            </div>
            <div className="flex items-center gap-2.5">
              <span className="text-slate-400">
                {answeredCount}/{quizzes.length} answered
              </span>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                  submissionResult
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                    : 'bg-slate-800 text-slate-300 border-slate-700'
                }`}
              >
                {submissionResult ? 'Completed' : 'In Progress'}
              </span>
            </div>
            <div className="w-full h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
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
          </div>

          {quizzes.map((quiz, qIdx) => {
            const evalResult = submissionResult?.results?.find((r) => r.quiz_id === quiz.id);

            // Parse options safely
            let options = [];
            if (Array.isArray(quiz.options)) {
              options = quiz.options;
            } else if (typeof quiz.options === 'string') {
              try {
                options = JSON.parse(quiz.options);
              } catch {}
            }

            const selectedAnswerId = String(
              evalResult?.selected_option ?? selectedAnswers[quiz.id] ?? ''
            ).trim().toUpperCase();
            const correctAnswerId = String(
              evalResult?.correct_answer ?? quiz.correct_answer ?? ''
            ).trim().toUpperCase();
            const selectedOption = options.find(
              (option) => String(option.id).trim().toUpperCase() === selectedAnswerId
            );
            const correctOption = options.find(
              (option) => String(option.id).trim().toUpperCase() === correctAnswerId
            );

            return (
              <div
                key={quiz.id}
                className="bg-[#121827] border border-slate-800/80 rounded-2xl p-5 shadow-lg"
              >
                {/* Question Header */}
                <div className="flex items-start justify-between gap-3 mb-3">
                  <div className="flex items-start gap-3">
                    <span className="w-6 h-6 rounded-lg bg-indigo-950 text-indigo-400 border border-indigo-800 flex items-center justify-center font-bold text-xs shrink-0 mt-0.5">
                      {qIdx + 1}
                    </span>
                    <div>
                      <div className="flex items-center gap-2 mb-1">
                        {quiz.question_type && (
                          <span className="px-2 py-0.5 rounded text-[10px] uppercase font-semibold tracking-wider bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                            {quiz.question_type.replace('_', ' ')}
                          </span>
                        )}
                        {quiz.timestamp && (
                          <span className="text-[11px] text-slate-400 font-mono">
                            Lecture [{quiz.timestamp}]
                          </span>
                        )}
                      </div>
                      <h4 className="text-sm font-semibold text-white leading-relaxed">
                        {quiz.question}
                      </h4>
                    </div>
                  </div>

                  {evalResult && (
                    <span
                      className={`text-xs px-2.5 py-1 rounded-full border font-semibold inline-flex items-center gap-1 shrink-0 ${
                        evalResult.is_correct
                          ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                          : 'bg-red-500/20 text-red-300 border-red-500/40'
                      }`}
                    >
                      {evalResult.is_correct ? (
                        <>
                          <Check className="w-3.5 h-3.5" />
                          Correct (+1)
                        </>
                      ) : (
                        <>
                          <X className="w-3.5 h-3.5" />
                          Incorrect
                        </>
                      )}
                    </span>
                  )}
                </div>

                {/* 4 Options Grid */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 mt-3">
                  {options.map((opt) => {
                    const optId = opt.id;
                    const isSelected =
                      String(optId).trim().toUpperCase() === selectedAnswerId;
                    const isCorrect = String(optId).trim().toUpperCase() === correctAnswerId;
                    let optionState = 'default';
                    let badgeClass = 'quiz-option-badge';
                    let feedbackIcon = null;

                    if (submissionResult) {
                      if (isCorrect) {
                        optionState = 'correct';
                        badgeClass = 'quiz-option-badge quiz-option-badge-correct';
                        feedbackIcon = <Check className="w-4 h-4 text-emerald-400 shrink-0" />;
                      } else if (isSelected && !isCorrect) {
                        optionState = 'incorrect';
                        badgeClass = 'quiz-option-badge quiz-option-badge-incorrect';
                        feedbackIcon = <X className="w-4 h-4 text-red-400 shrink-0" />;
                      } else {
                        optionState = 'disabled';
                      }
                    } else if (isSelected) {
                      optionState = 'selected';
                      badgeClass = 'quiz-option-badge quiz-option-badge-selected';
                      feedbackIcon = <Check className="w-4 h-4 text-indigo-400 shrink-0" />;
                    }

                    return (
                      <button
                        key={optId}
                        type="button"
                        onClick={() => handleSelectOption(quiz.id, optId)}
                        disabled={Boolean(submissionResult)}
                        className={`quiz-answer-option quiz-answer-option-${optionState} text-left p-3.5 rounded-xl border flex items-center justify-between gap-2 transition-all min-h-[48px] cursor-pointer`}
                        aria-pressed={isSelected}
                      >
                        <div className="flex items-center gap-3">
                          <span
                            className={`w-6 h-6 rounded-lg flex items-center justify-center font-bold text-xs shrink-0 ${badgeClass}`}
                          >
                            {optId}
                          </span>
                          <span className="text-xs leading-snug break-words min-w-0">{opt.text}</span>
                        </div>
                        {feedbackIcon}
                      </button>
                    );
                  })}
                </div>

                {evalResult && (
                  <div className="grid gap-2 sm:grid-cols-2 mt-3.5 text-xs">
                    <div className="rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-700 dark:bg-slate-900/70">
                      <p className="font-semibold text-slate-700 dark:text-slate-300">Your answer</p>
                      <p className="mt-1 text-slate-600 dark:text-slate-400">
                        {selectedAnswerId
                          ? `${selectedAnswerId}${selectedOption?.text ? `. ${selectedOption.text}` : ''}`
                          : 'Not answered'}
                      </p>
                    </div>
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 dark:border-emerald-500/30 dark:bg-emerald-500/10">
                      <p className="font-semibold text-emerald-700 dark:text-emerald-300">Correct answer</p>
                      <p className="mt-1 text-emerald-800 dark:text-emerald-200">
                        {correctAnswerId
                          ? `${correctAnswerId}${correctOption?.text ? `. ${correctOption.text}` : ''}`
                          : 'Unavailable'}
                      </p>
                    </div>
                  </div>
                )}

                {/* Grounding Explanation */}
                {submissionResult && quiz.explanation && (
                  <div className="mt-3.5 p-3 bg-slate-900/90 border border-slate-800 rounded-xl text-xs text-slate-300">
                    <span className="font-semibold text-indigo-400 block mb-1">
                      📖 Grounded Lecture Explanation:
                    </span>
                    <p className="text-slate-400 leading-relaxed">{quiz.explanation}</p>
                  </div>
                )}
              </div>
            );
          })}

          {/* Submission Bar */}
          <div className="bg-[#121827] border border-slate-800/80 rounded-2xl p-4 flex flex-col sm:flex-row items-center justify-between gap-3 shadow-lg">
            <span className="text-xs text-slate-400">
              {answeredCount} of {quizzes.length} questions answered
            </span>

            {!submissionResult ? (
              <button
                type="button"
                onClick={handleSubmit}
                disabled={submitting || answeredCount === 0}
                className="w-full sm:w-auto px-6 py-2.5 bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 text-white text-xs font-semibold rounded-xl shadow-lg shadow-indigo-600/30 transition disabled:opacity-50 inline-flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Grading Quiz...
                  </>
                ) : (
                  <>
                    <Trophy className="w-4 h-4" />
                    Submit Quiz & Calculate Score
                  </>
                )}
              </button>
            ) : (
              <div className="flex items-center gap-2.5 w-full sm:w-auto">
                <button
                  type="button"
                  onClick={handleRetake}
                  className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold rounded-xl border border-slate-700 transition"
                >
                  Retake Quiz
                </button>
                <button
                  type="button"
                  onClick={handleGenerate}
                  disabled={generating}
                  className="px-4 py-2 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 text-white text-xs font-semibold rounded-xl transition inline-flex items-center gap-1.5"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Generate Fresh Quiz
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
