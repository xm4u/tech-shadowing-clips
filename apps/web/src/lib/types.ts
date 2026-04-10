export type VideoStatus =
  | "uploaded"
  | "downloading"
  | "processing"
  | "transcribed"
  | "failed";

export type ClipCategory =
  | "recommended"
  | "shadowing"
  | "vocabulary"
  | "interview"
  | "general";

export interface Video {
  id: number;
  source_type: "upload" | "youtube";
  source_url: string | null;
  webpage_url: string | null;
  title: string | null;
  filename: string;
  original_filename: string;
  duration_seconds: number;
  status: VideoStatus;
  error_message: string | null;
  download_progress: number | null;
  downloaded_bytes: number | null;
  download_total_bytes: number | null;
  download_speed: number | null;
  download_eta: number | null;
  created_at: string;
  updated_at: string;
  media_url: string;
  transcript_text?: string | null;
}

export interface Clip {
  id: number;
  video_id: number;
  start_time: number;
  end_time: number;
  duration: number;
  transcript: string;
  importance_score: number | null;
  shadowing_score: number | null;
  vocabulary_score: number | null;
  technical_score: number | null;
  completeness_score: number | null;
  difficulty: "A2" | "B1" | "B2" | "C1" | null;
  category: ClipCategory | null;
  useful_phrases: string[];
  is_recommended: boolean;
  is_useful: boolean;
  personal_notes: string;
  created_at: string;
}

export interface Health {
  status: string;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  ytdlp_available: boolean;
  lm_studio_available: boolean;
  whisper_model: string;
}

export interface AIResponse<T = Record<string, unknown>> {
  data: T;
  model: string;
}

export interface Analysis {
  importance_score: number;
  shadowing_score: number;
  vocabulary_score: number;
  technical_score: number;
  completeness_score: number;
  difficulty: string;
  category: ClipCategory;
  why_useful: string;
  useful_phrases: string[];
  phrasal_verbs: Array<{ phrase: string; meaning: string; example: string }>;
  technical_terms: Array<{
    term: string;
    simple_explanation: string;
    example: string;
  }>;
  speaking_question: string;
  model_answer: string;
}

export interface ClipAnalysisJob {
  video_id: number;
  status: "idle" | "queued" | "running" | "complete" | "failed";
  total_clips: number;
  analyzed_clips: number;
  recommended_clips: number;
  error_message: string | null;
}

export interface QuizItem {
  question: string;
  model_answer: string | boolean;
  options?: string[];
}

export interface Quiz {
  multiple_choice: QuizItem[];
  true_false: QuizItem[];
  short_answer: QuizItem[];
  speaking_prompts: QuizItem[];
}
