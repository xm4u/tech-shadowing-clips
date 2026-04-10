import type {
  AIResponse,
  Analysis,
  Clip,
  ClipAnalysisJob,
  Health,
  Quiz,
  Video,
} from "./types";

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const hasBody = init?.body !== undefined && init.body !== null;
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...(hasBody && !(init?.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      message = body.detail ?? message;
    } catch {
      // Keep the HTTP fallback when the backend did not return JSON.
    }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const mediaUrl = (path: string) => `${API_URL}${path}`;

export const api = {
  health: () => request<Health>("/health"),
  videos: () => request<Video[]>("/videos"),
  video: (id: number) => request<Video>(`/videos/${id}`),
  upload: (file: File) => {
    const data = new FormData();
    data.append("file", file);
    return request<Video>("/videos", { method: "POST", body: data });
  },
  importYouTube: (url: string) =>
    request<Video>("/videos/youtube", {
      method: "POST",
      body: JSON.stringify({ url }),
    }),
  process: (id: number) =>
    request<Video>(`/videos/${id}/process`, { method: "POST" }),
  deleteVideo: (id: number) =>
    request<void>(`/videos/${id}`, { method: "DELETE" }),
  clips: (videoId: number) => request<Clip[]>(`/videos/${videoId}/clips`),
  updateClip: (id: number, updates: Partial<Pick<Clip, "is_useful" | "personal_notes">>) =>
    request<Clip>(`/clips/${id}`, {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),
  analyze: (id: number) =>
    request<AIResponse<Analysis>>(`/clips/${id}/analyze`, { method: "POST" }),
  analyzeClips: (videoId: number) =>
    request<ClipAnalysisJob>(`/videos/${videoId}/analyze-clips`, {
      method: "POST",
    }),
  analysisStatus: (videoId: number) =>
    request<ClipAnalysisJob>(`/videos/${videoId}/analysis-status`),
  quiz: (id: number) =>
    request<AIResponse<Quiz>>(`/clips/${id}/quiz`, { method: "POST" }),
};
