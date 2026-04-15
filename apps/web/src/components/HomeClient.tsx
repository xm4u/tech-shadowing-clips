"use client";

import { useCallback, useEffect, useState } from "react";
import { IconAlertCircle, IconCircleCheck } from "@tabler/icons-react";
import { api } from "@/lib/api";
import type { Health, Video } from "@/lib/types";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { ImportPanel } from "./ImportPanel";
import { VideoList } from "./VideoList";

export function HomeClient() {
  const [videos, setVideos] = useState<Video[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [processingId, setProcessingId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [notice, setNotice] = useState<{
    kind: "error" | "success";
    text: string;
  } | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [videoList, healthStatus] = await Promise.all([
        api.videos(),
        api.health(),
      ]);
      setVideos(videoList);
      setHealth(healthStatus);
    } catch (error) {
      setNotice({
        kind: "error",
        text:
          error instanceof Error
            ? error.message
            : "Cannot reach the local backend.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([api.videos(), api.health()])
      .then(([videoList, healthStatus]) => {
        if (!active) return;
        setVideos(videoList);
        setHealth(healthStatus);
      })
      .catch((error) => {
        if (active)
          setNotice({
            kind: "error",
            text:
              error instanceof Error
                ? error.message
                : "Cannot reach the local backend.",
          });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!videos.some((video) => video.status === "downloading")) return;
    const timer = window.setTimeout(() => void refresh(), 1000);
    return () => window.clearTimeout(timer);
  }, [refresh, videos]);

  async function runAction(action: () => Promise<Video>, success: string) {
    setBusy(true);
    setNotice(null);
    try {
      await action();
      setNotice({ kind: "success", text: success });
    } catch (error) {
      setNotice({
        kind: "error",
        text: error instanceof Error ? error.message : "The operation failed.",
      });
    } finally {
      setBusy(false);
      await refresh();
    }
  }

  async function processVideo(video: Video) {
    setProcessingId(video.id);
    setNotice({
      kind: "success",
      text: "Processing locally. Whisper is transcribing the full audio and building practice clips.",
    });
    try {
      await api.process(video.id);
      setNotice({
        kind: "success",
        text: "Transcript and practice clips are ready.",
      });
    } catch (error) {
      setNotice({
        kind: "error",
        text: error instanceof Error ? error.message : "Processing failed.",
      });
    } finally {
      setProcessingId(null);
      await refresh();
    }
  }

  async function deleteVideo(video: Video) {
    const name = video.title || video.original_filename;
    if (
      !window.confirm(
        `Delete "${name}"? This permanently removes the video, audio, transcript, clips, notes, analyses, and quizzes from this device.`,
      )
    ) {
      return;
    }
    setDeletingId(video.id);
    setNotice(null);
    try {
      await api.deleteVideo(video.id);
      setNotice({ kind: "success", text: "Video and all local data deleted." });
    } catch (error) {
      setNotice({
        kind: "error",
        text: error instanceof Error ? error.message : "Deletion failed.",
      });
    } finally {
      setDeletingId(null);
      await refresh();
    }
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-5 py-10 md:px-8 md:py-14">
      <ImportPanel
        busy={busy}
        onUpload={(file) =>
          runAction(
            () => api.upload(file),
            "Video uploaded. Choose Process when you are ready.",
          )
        }
        onImport={(url) =>
          runAction(
            () => api.importYouTube(url),
            "YouTube download started. Progress appears below.",
          )
        }
      />

      {notice ? (
        <Alert
          className="mt-5"
          variant={notice.kind === "error" ? "destructive" : "default"}
          role="status"
        >
          {notice.kind === "error" ? <IconAlertCircle /> : <IconCircleCheck />}
          <AlertDescription>{notice.text}</AlertDescription>
        </Alert>
      ) : null}

      <VideoList
        videos={videos}
        loading={loading}
        processingId={processingId}
        deletingId={deletingId}
        onProcess={processVideo}
        onDelete={deleteVideo}
      />
    </main>
  );
}

function Service({
  name,
  ready,
  loading,
}: {
  name: string;
  ready: boolean;
  loading: boolean;
}) {
  return (
    <Badge variant={loading ? "outline" : ready ? "default" : "destructive"}>
      {name}
    </Badge>
  );
}
