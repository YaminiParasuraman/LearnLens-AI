export const statsData = [
  {
    id: 'videos',
    label: 'My Videos',
    value: '3',
    icon: 'Play',
    color: 'blue',
    bgColor: 'bg-blue-600',
    cardBg: 'bg-[#121c33]/90',
    borderColor: 'border-blue-500/20'
  },
  {
    id: 'conversations',
    label: 'Conversations',
    value: '5',
    icon: 'MessageSquare',
    color: 'emerald',
    bgColor: 'bg-emerald-600',
    cardBg: 'bg-[#0f2425]/90',
    borderColor: 'border-emerald-500/20'
  },
  {
    id: 'notes',
    label: 'Notes',
    value: '2',
    icon: 'BookOpen',
    color: 'purple',
    bgColor: 'bg-purple-600',
    cardBg: 'bg-[#1d1633]/90',
    borderColor: 'border-purple-500/20'
  },
  {
    id: 'quizzes',
    label: 'Quizzes',
    value: '2',
    icon: 'Trophy',
    color: 'amber',
    bgColor: 'bg-amber-600',
    cardBg: 'bg-[#291c13]/90',
    borderColor: 'border-amber-500/20'
  }
];

export const currentVideoData = {
  id: 1,
  title: 'Introduction to Machine Learning',
  duration: '12:30',
  currentTime: '0:45',
  currentProgress: 6, // 45s out of 750s (~6%)
  lectureSlide: {
    title: 'Neural Network Architecture',
    layers: [
      { name: 'Input Layer', count: 4, color: '#3b82f6' },
      { name: 'Hidden Layers', count: 5, color: '#f59e0b' },
      { name: 'Output Layer', count: 3, color: '#10b981' }
    ]
  },
  transcript: [
    {
      time: '00:00',
      seconds: 0,
      text: 'Today we will discuss the working of neural networks...'
    },
    {
      time: '00:45',
      seconds: 45,
      active: true,
      text: 'A neural network consists of an input layer, hidden layers...'
    },
    {
      time: '01:20',
      seconds: 80,
      text: 'These layers help the model learn complex patterns...'
    },
    {
      time: '02:05',
      seconds: 125,
      text: 'Weights and biases are adjusted iteratively during training...'
    },
    {
      time: '03:15',
      seconds: 195,
      text: 'Backpropagation computes the gradient of the loss function...'
    }
  ]
};

export const chatData = {
  userQuery: 'What are the three layers of a neural network?',
  aiAnswer: 'A neural network consists of an input layer, hidden layers, and an output layer.',
  evidence: {
    segmentId: '#101',
    timeRange: '00:45 – 01:10',
    summary: "Teacher's visual demonstration shows the input, hidden, and output layers.",
    slideTitle: 'Neural Network Architecture'
  },
  teacherExplanation:
    'The teacher explains that neural networks have an input layer, one or more hidden layers, and an output layer to produce predictions.'
};

export const studyNotesData = [
  {
    id: 1,
    title: '1. Neural Networks Overview',
    description: 'Structure and working principle...',
    timestamp: '00:45'
  },
  {
    id: 2,
    title: '2. Machine Learning Basics',
    description: 'Key concepts and examples...',
    timestamp: '02:10'
  }
];

export const quizData = {
  id: 1,
  question: '1. What is a neural network?',
  options: [
    { id: 'A', text: 'A computer game', correct: false },
    { id: 'B', text: 'A model inspired by the brain', correct: true },
    { id: 'C', text: 'A type of database', correct: false }
  ],
  selectedOptionId: 'B'
};

