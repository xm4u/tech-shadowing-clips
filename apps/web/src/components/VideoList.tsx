"use client";

import Link from "next/link";
import {
  IconArrowRight,
  IconPlayerPlay,
  IconTrash,
  IconVideo,
} from "@tabler/icons-react";
import { formatDuration } from "@/lib/format";
import type { Video } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { StatusBadge } from "./StatusBadge";

interface VideoListProps {
  videos: Video[];
  loading: boolean;
  processingId: number | null;
  deletingId: number | null;
  onProcess: (video: Video) => Promise<void>;
  onDelete: (video: Video) => Promise<void>;
}

export function VideoList({
  videos,
  loading,
  processingId,
  deletingId,
  onProcess,
  onDelete,
}: VideoListProps) {
  return (
    <section className="mt-10" aria-labelledby="videos-heading">
      <Card className="gap-0 pb-0">
        <CardHeader className="border-b">
          <CardTitle id="videos-heading">Recent videos</CardTitle>
          <CardDescription>
            Your local library of imported talks and generated clips.
          </CardDescription>
          <CardAction className="text-xs text-muted-foreground">
            {videos.length} {videos.length === 1 ? "video" : "videos"}
          </CardAction>
        </CardHeader>
        <CardContent className="p-0">
          {loading ? (
            <div className="flex flex-col gap-4 p-6">
              {[0, 1, 2].map((item) => (
                <Skeleton key={item} className="h-16 w-full" />
              ))}
            </div>
          ) : videos.length === 0 ? (
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <IconVideo />
                </EmptyMedia>
                <EmptyTitle>No videos yet</EmptyTitle>
                <EmptyDescription>
                  Your imported clips will appear here.
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            videos.map((video) => (
              <Link href={`/videos/${video.id}`} key={video.id}>
                <article className="grid min-h-24 items-center gap-4 border-b p-5 last:border-b-0 md:grid-cols-[minmax(0,1fr)_auto_auto] hover:bg-accent/50">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      <span className="font-medium">
                        {video.source_type === "youtube" ? "YouTube" : "Local"}
                      </span>
                      <span aria-hidden="true">/</span>
                      <span>{formatDuration(video.duration_seconds)}</span>
                    </div>
                    <h3 className="mt-1 truncate font-heading text-base font-medium">
                      {video.title || video.original_filename}
                    </h3>
                    {video.error_message ? (
                      <p className="mt-1 line-clamp-1 text-xs text-destructive">
                        {video.error_message}
                      </p>
                    ) : null}
                    {video.status === "downloading" ? (
                      <DownloadProgress video={video} />
                    ) : null}
                  </div>
                  <StatusBadge
                    status={
                      processingId === video.id ? "processing" : video.status
                    }
                  />
                  <div className="flex gap-2 md:justify-end">
                    {video.status !== "downloading" &&
                    video.status !== "transcribed" ? (
                      <Button
                        variant="outline"
                        disabled={processingId !== null || deletingId !== null}
                        onClick={() => void onProcess(video)}
                      >
                        {processingId === video.id ? (
                          <Spinner data-icon="inline-start" />
                        ) : (
                          <IconPlayerPlay data-icon="inline-start" />
                        )}
                        {processingId === video.id ? "Processing…" : "Process"}
                      </Button>
                    ) : null}
                    <Button
                      variant="destructive"
                      disabled={
                        video.status === "downloading" ||
                        processingId !== null ||
                        deletingId !== null
                      }
                      onClick={() => void onDelete(video)}
                    >
                      {deletingId === video.id ? (
                        <Spinner data-icon="inline-start" />
                      ) : (
                        <IconTrash data-icon="inline-start" />
                      )}
                      {deletingId === video.id ? "Deleting…" : "Delete"}
                    </Button>
                  </div>
                </article>
              </Link>
            ))
          )}
        </CardContent>
      </Card>
    </section>
  );
}

function DownloadProgress({ video }: { video: Video }) {
  const progress = Math.min(100, Math.max(0, video.download_progress ?? 0));

  return (
    <div
      className="mt-2 max-w-md"
      aria-label={`YouTube download ${Math.round(progress)}%`}
    >
      <div
        className="h-1.5 overflow-hidden rounded-full bg-secondary"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress)}
      >
        <div
          className="h-full rounded-full bg-primary transition-[width] duration-300"
          style={{ width: `${progress}%` }}
        />
      </div>
      <p className="mt-1 text-xs tabular-nums text-muted-foreground">
        Downloading {Math.round(progress)}%
      </p>
    </div>
  );
}
