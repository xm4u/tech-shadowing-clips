"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import {
  IconAlertCircle,
  IconArrowLeft,
  IconBookmark,
  IconBrain,
  IconEye,
  IconEyeOff,
  IconListDetails,
  IconPlayerPlay,
  IconRepeat,
  IconSparkles,
  IconTrash,
} from "@tabler/icons-react";
import { api, mediaUrl } from "@/lib/api";
import { formatDuration, formatTimestamp } from "@/lib/format";
import type {
  Analysis,
  Clip,
  ClipAnalysisJob,
  Quiz,
  QuizItem,
  Video,
} from "@/lib/types";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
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
import {
  Field,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field";
import { Separator } from "@/components/ui/separator";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarSeparator,
  SidebarTrigger,
} from "@/components/ui/sidebar";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { StatusBadge } from "./StatusBadge";

type ClipFilter =
  | "recommended"
  | "all"
  | "shadowing"
  | "vocabulary"
  | "interview";

const CLIP_FILTERS: ClipFilter[] = [
  "recommended",
  "all",
  "shadowing",
  "vocabulary",
  "interview",
];
const FILTER_LABELS: Record<ClipFilter, string> = {
  recommended: "Recommended clips",
  all: "All clips",
  shadowing: "Shadowing clips",
  vocabulary: "Vocabulary clips",
  interview: "Interview clips",
};
function topSpecialtyClipIds(
  clips: Clip[],
  scoreField: "shadowing_score" | "vocabulary_score",
  category: "shadowing" | "vocabulary",
) {
  const categorized = clips.filter((clip) => clip.category === category).map((clip) => clip.id);
  const scored = clips
    .filter((clip) => clip[scoreField] !== null)
    .sort(
      (left, right) =>
        (right[scoreField] ?? 0) - (left[scoreField] ?? 0) ||
        (right.importance_score ?? 0) - (left.importance_score ?? 0) ||
        left.start_time - right.start_time,
    );
  const limit = Math.ceil(scored.length * 0.25);
  return new Set([...categorized, ...scored.slice(0, limit).map((clip) => clip.id)]);
}

export function VideoWorkspace() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const videoId = Number(params.id);
  const playerRef = useRef<HTMLVideoElement>(null);
  const [video, setVideo] = useState<Video | null>(null);
  const [clips, setClips] = useState<Clip[]>([]);
  const [clipFilter, setClipFilter] = useState<ClipFilter>("recommended");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [loop, setLoop] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [transcriptVisible, setTranscriptVisible] = useState(true);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [analysisJob, setAnalysisJob] = useState<ClipAnalysisJob | null>(null);
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [busy, setBusy] = useState<
    "process" | "delete" | "analysis" | "batch-analysis" | "quiz" | null
  >(null);
  const [error, setError] = useState<string | null>(null);

  const shadowingClipIds = topSpecialtyClipIds(clips, "shadowing_score", "shadowing");
  const vocabularyClipIds = topSpecialtyClipIds(clips, "vocabulary_score", "vocabulary");
  const filteredClips = clips.filter((clip) => {
    if (clipFilter === "all") return true;
    if (clipFilter === "recommended") return clip.is_recommended;
    if (clipFilter === "shadowing") return shadowingClipIds.has(clip.id);
    if (clipFilter === "vocabulary") return vocabularyClipIds.has(clip.id);
    return clip.category === clipFilter;
  });
  const selected =
    filteredClips.find((clip) => clip.id === selectedId) ??
    filteredClips[0] ??
    null;
  const selectedStart = selected?.start_time;
  const selectedClipId = selected?.id;

  useEffect(() => {
    if (!Number.isFinite(videoId)) return;
    Promise.all([
      api.video(videoId),
      api.clips(videoId),
      api.analysisStatus(videoId),
    ])
      .then(([nextVideo, nextClips, nextJob]) => {
        setVideo(nextVideo);
        setClips(nextClips);
        setAnalysisJob(nextJob);
        if (nextJob.status === "queued" || nextJob.status === "running") {
          setBusy("batch-analysis");
        }
        if (nextJob.status === "failed" && nextJob.error_message) {
          setError(nextJob.error_message);
        }
        setSelectedId(
          nextClips.find((clip) => clip.is_recommended)?.id ??
            nextClips[0]?.id ??
            null,
        );
      })
      .catch((reason) =>
        setError(
          reason instanceof Error
            ? reason.message
            : "Unable to load this video.",
        ),
      );
  }, [videoId]);

  useEffect(() => {
    if (analysisJob?.status !== "queued" && analysisJob?.status !== "running")
      return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function pollAnalysis() {
      try {
        const [nextJob, nextClips] = await Promise.all([
          api.analysisStatus(videoId),
          api.clips(videoId),
        ]);
        if (!active) return;
        setAnalysisJob(nextJob);
        setClips(nextClips);
        if (nextJob.status === "failed") {
          setBusy(null);
          setError(nextJob.error_message || "LM Studio clip analysis failed.");
        } else if (nextJob.status === "complete") {
          setBusy(null);
          setClipFilter("recommended");
          setSelectedId(
            nextClips.find((clip) => clip.is_recommended)?.id ??
              nextClips[0]?.id ??
              null,
          );
        } else {
          timer = setTimeout(pollAnalysis, 2000);
        }
      } catch (reason) {
        if (!active) return;
        setBusy(null);
        setError(
          reason instanceof Error
            ? reason.message
            : "Could not read analysis progress.",
        );
      }
    }

    timer = setTimeout(pollAnalysis, 500);
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [analysisJob?.status, videoId]);

  useEffect(() => {
    if (selectedStart === undefined || !playerRef.current) return;
    playerRef.current.currentTime = selectedStart;
    setAnalysis(null);
    setQuiz(null);
  }, [selectedClipId, selectedStart]);

  useEffect(() => {
    if (playerRef.current) playerRef.current.playbackRate = speed;
  }, [speed]);

  function playFromStart() {
    if (!selected || !playerRef.current) return;
    playerRef.current.currentTime = selected.start_time;
    playerRef.current.play().catch(() => undefined);
  }

  function onTimeUpdate() {
    if (!selected || !playerRef.current) return;
    if (playerRef.current.currentTime >= selected.end_time) {
      if (loop) {
        playerRef.current.currentTime = selected.start_time;
        playerRef.current.play().catch(() => undefined);
      } else {
        playerRef.current.pause();
        playerRef.current.currentTime = selected.end_time;
      }
    }
  }

  async function processCurrentVideo() {
    if (!video) return;
    setBusy("process");
    setError(null);
    try {
      const nextVideo = await api.process(video.id);
      const nextClips = await api.clips(video.id);
      setVideo(nextVideo);
      setClips(nextClips);
      setSelectedId(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Processing failed.");
    } finally {
      setBusy(null);
    }
  }

  async function deleteCurrentVideo() {
    if (!video) return;
    const name = video.title || video.original_filename;
    if (
      !window.confirm(
        `Delete "${name}"? This permanently removes the video, audio, transcript, clips, notes, analyses, and quizzes from this device.`,
      )
    ) {
      return;
    }
    setBusy("delete");
    setError(null);
    try {
      await api.deleteVideo(video.id);
      router.replace("/");
      router.refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Deletion failed.");
      setBusy(null);
    }
  }

  async function updateSelected(
    updates: Partial<Pick<Clip, "is_useful" | "personal_notes">>,
  ) {
    if (!selected) return;
    try {
      const updated = await api.updateClip(selected.id, updates);
      setClips((items) =>
        items.map((item) => (item.id === updated.id ? updated : item)),
      );
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not save the clip.",
      );
    }
  }

  async function runAnalysis() {
    if (!selected) return;
    setBusy("analysis");
    setError(null);
    try {
      setAnalysis((await api.analyze(selected.id)).data);
      setClips(await api.clips(videoId));
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "LM Studio analysis failed.",
      );
    } finally {
      setBusy(null);
    }
  }

  async function runBatchAnalysis() {
    setBusy("batch-analysis");
    setError(null);
    try {
      const nextJob = await api.analyzeClips(videoId);
      setAnalysisJob(nextJob);
      if (nextJob.status === "complete") {
        const nextClips = await api.clips(videoId);
        setClips(nextClips);
        setBusy(null);
        setClipFilter("recommended");
        setSelectedId(
          nextClips.find((clip) => clip.is_recommended)?.id ?? null,
        );
      }
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "LM Studio clip analysis failed.",
      );
      setBusy(null);
    }
  }

  async function runQuiz() {
    if (!selected) return;
    setBusy("quiz");
    setError(null);
    try {
      setQuiz((await api.quiz(selected.id)).data);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "LM Studio quiz generation failed.",
      );
    } finally {
      setBusy(null);
    }
  }

  if (!video) {
    return (
      <main className="grid min-h-[60vh] place-items-center">
        {error ? (
          <Alert variant="destructive" className="max-w-lg">
            <IconAlertCircle />
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Spinner /> Loading local video…
          </div>
        )}
      </main>
    );
  }

  return (
    <SidebarProvider
      className="min-h-[calc(100svh-4rem)]"
      style={{ "--sidebar-width": "25rem" } as CSSProperties}
    >
      <Sidebar
        variant="inset"
        collapsible="offcanvas"
        className="top-16 h-[calc(100svh-4rem)]"
      >
        <SidebarHeader className="gap-3 p-4">
          <div className="flex items-center justify-between gap-2">
            <Button asChild variant="ghost" size="sm">
              <Link href="/">
                <IconArrowLeft data-icon="inline-start" /> Back to videos
              </Link>
            </Button>
            {/* <SidebarTrigger /> */}
          </div>
          <div className="flex flex-col gap-2">
            <h1 className="font-heading text-xl font-medium tracking-tight">
              {video.title || video.original_filename}
            </h1>
            <StatusBadge
              status={busy === "process" ? "processing" : video.status}
            />
            <p className="text-xs leading-5 text-muted-foreground">
              {video.source_type === "youtube"
                ? "YouTube import"
                : "Local upload"}{" "}
              · {formatDuration(video.duration_seconds)}
            </p>
            {video.webpage_url || video.source_url ? (
              <Button
                asChild
                variant="link"
                size="sm"
                className="h-auto justify-start p-0"
              >
                <a
                  href={video.webpage_url || video.source_url || undefined}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open original URL
                </a>
              </Button>
            ) : null}
          </div>
          <div className="flex flex-wrap gap-2">
            {video.status !== "transcribed" &&
            video.status !== "downloading" ? (
              <Button
                className="flex-1"
                disabled={busy !== null}
                onClick={() => void processCurrentVideo()}
              >
                {busy === "process" ? (
                  <Spinner data-icon="inline-start" />
                ) : (
                  <IconPlayerPlay data-icon="inline-start" />
                )}
                {busy === "process" ? "Processing locally…" : "Process video"}
              </Button>
            ) : null}
            {clips.length ? (
              <Button
                className="flex-1"
                variant="secondary"
                disabled={busy !== null}
                onClick={() => void runBatchAnalysis()}
              >
                {busy === "batch-analysis" ? (
                  <Spinner data-icon="inline-start" />
                ) : (
                  <IconSparkles data-icon="inline-start" />
                )}
                {busy === "batch-analysis"
                  ? `Analyzing ${analysisJob?.analyzed_clips ?? 0}/${analysisJob?.total_clips ?? clips.length}…`
                  : "Analyze all clips"}
              </Button>
            ) : null}
            <Button
              className="flex-1"
              variant="destructive"
              disabled={busy !== null}
              onClick={() => void deleteCurrentVideo()}
            >
              {busy === "delete" ? (
                <Spinner data-icon="inline-start" />
              ) : (
                <IconTrash data-icon="inline-start" />
              )}
              {busy === "delete" ? "Deleting…" : "Delete video"}
            </Button>
          </div>
        </SidebarHeader>
        <SidebarSeparator />
        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel className="justify-between">
              <span>{FILTER_LABELS[clipFilter]}</span>
              <Badge variant="secondary">{filteredClips.length}</Badge>
            </SidebarGroupLabel>
            <SidebarGroupContent>
              <ToggleGroup
                type="single"
                variant="outline"
                spacing={1}
                value={clipFilter}
                className="mb-3 flex-wrap justify-start px-2"
                onValueChange={(value) => {
                  if (value) setClipFilter(value as ClipFilter);
                }}
              >
                {CLIP_FILTERS.map((filter) => (
                  <ToggleGroupItem key={filter} value={filter} size="sm">
                    {FILTER_LABELS[filter]}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
              {filteredClips.length ? (
                <SidebarMenu>
                  {filteredClips.map((clip, index) => (
                    <SidebarMenuItem key={clip.id}>
                      <SidebarMenuButton
                        className="h-auto items-start py-3"
                        isActive={selected?.id === clip.id}
                        onClick={() => setSelectedId(clip.id)}
                      >
                        <div className="min-w-0">
                          <span className="text-xs text-muted-foreground">
                            Clip {String(index + 1)} ·{" "}
                            {formatTimestamp(clip.start_time)}–
                            {formatTimestamp(clip.end_time)}
                          </span>
                          <p className="mt-1 line-clamp-2 text-sm leading-5">
                            {clip.transcript}
                          </p>
                          {clip.category ? (
                            <Badge
                              className="mt-2 capitalize"
                              variant="outline"
                            >
                              {clip.category}
                            </Badge>
                          ) : null}
                        </div>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  ))}
                </SidebarMenu>
              ) : (
                <Empty className="border-0 p-6">
                  <EmptyHeader>
                    <EmptyMedia variant="icon">
                      <IconListDetails />
                    </EmptyMedia>
                    <EmptyTitle>
                      {clips.length
                        ? `No ${FILTER_LABELS[clipFilter].toLowerCase()}`
                        : "No clips yet"}
                    </EmptyTitle>
                    <EmptyDescription>
                      {clips.length
                        ? `No clips match ${FILTER_LABELS[clipFilter].toLowerCase()}. Use All clips to see every candidate.`
                        : "Process this video to build practice clips from the complete Whisper transcript."}
                    </EmptyDescription>
                  </EmptyHeader>
                </Empty>
              )}
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>
        <SidebarRail />
      </Sidebar>

      <SidebarInset>
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 p-4 md:p-6">
          <div className="flex items-center gap-3">
            <SidebarTrigger />
            <Separator orientation="vertical" className="h-4" />
            <p className="truncate text-sm text-muted-foreground">
              {selected
                ? `Clip ${filteredClips.findIndex((clip) => clip.id === selected.id) + 1}`
                : "Video workspace"}
            </p>
          </div>

          {error ? (
            <Alert variant="destructive">
              <IconAlertCircle />
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          {/* <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
            {COUNT_ITEMS.map(({ key, label }) => (
              <Card size="sm" key={key}>
                <CardContent className="flex items-baseline justify-between gap-2 py-3">
                  <span className="text-xs text-muted-foreground">{label}</span>
                  <strong className="font-heading text-lg">{clipCounts[key]}</strong>
                </CardContent>
              </Card>
            ))}
          </div> */}

          {selected ? (
            <>
              <Card>
                <CardContent className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
                  <FieldSet>
                    <FieldLegend variant="label">Playback</FieldLegend>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        onClick={() => {
                          setLoop(false);
                          playFromStart();
                        }}
                      >
                        <IconPlayerPlay data-icon="inline-start" /> Listen once
                      </Button>
                      <Button variant="outline" onClick={playFromStart}>
                        <IconRepeat data-icon="inline-start" /> Replay
                      </Button>
                    </div>
                  </FieldSet>
                  <FieldSet>
                    <FieldLegend variant="label">Loop</FieldLegend>
                    <ToggleGroup
                      type="single"
                      variant="outline"
                      spacing={0}
                      value={loop ? "on" : "off"}
                      onValueChange={(value) => {
                        if (!value) return;
                        const nextLoop = value === "on";
                        setLoop(nextLoop);
                        if (nextLoop) playFromStart();
                      }}
                    >
                      <ToggleGroupItem value="off">Off</ToggleGroupItem>
                      <ToggleGroupItem value="on">On</ToggleGroupItem>
                    </ToggleGroup>
                  </FieldSet>
                  <FieldSet>
                    <FieldLegend variant="label">Speed</FieldLegend>
                    <ToggleGroup
                      type="single"
                      variant="outline"
                      spacing={0}
                      value={String(speed)}
                      onValueChange={(value) => {
                        if (value) setSpeed(Number(value));
                      }}
                    >
                      {[0.75, 1, 1.25].map((rate) => (
                        <ToggleGroupItem key={rate} value={String(rate)}>
                          {rate}×
                        </ToggleGroupItem>
                      ))}
                    </ToggleGroup>
                  </FieldSet>
                  <FieldSet>
                    <FieldLegend variant="label">Practice mode</FieldLegend>
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setLoop(true);
                        setSpeed(0.75);
                        setTranscriptVisible(false);
                        playFromStart();
                      }}
                    >
                      <IconSparkles data-icon="inline-start" /> Shadowing mode
                    </Button>
                  </FieldSet>
                </CardContent>
              </Card>
            </>
          ) : null}

          <Card className="gap-0 py-0">
            <CardContent className="p-0">
              <div className="aspect-video max-h-[60svh] w-full bg-black">
                <video
                  ref={playerRef}
                  className="size-full bg-black object-contain"
                  src={mediaUrl(video.media_url)}
                  controls
                  preload="metadata"
                  onTimeUpdate={onTimeUpdate}
                />
              </div>
            </CardContent>
          </Card>

          {selected ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>Transcript</CardTitle>
                  <CardDescription>
                    {formatTimestamp(selected.start_time)}–
                    {formatTimestamp(selected.end_time)}
                  </CardDescription>
                  <CardAction>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setTranscriptVisible((value) => !value)}
                    >
                      {transcriptVisible ? (
                        <IconEyeOff data-icon="inline-start" />
                      ) : (
                        <IconEye data-icon="inline-start" />
                      )}
                      {transcriptVisible ? "Hide" : "Show"}
                    </Button>
                  </CardAction>
                </CardHeader>
                <CardContent>
                  {transcriptVisible ? (
                    <p className="max-w-4xl font-heading text-xl leading-9 font-medium tracking-tight">
                      {selected.transcript}
                    </p>
                  ) : (
                    <Empty className="border">
                      <EmptyHeader>
                        <EmptyMedia variant="icon">
                          <IconEyeOff />
                        </EmptyMedia>
                        <EmptyTitle>Transcript hidden</EmptyTitle>
                        <EmptyDescription>
                          Listen and repeat before revealing the text.
                        </EmptyDescription>
                      </EmptyHeader>
                    </Empty>
                  )}
                </CardContent>
                <CardFooter className="flex-wrap gap-2 border-t">
                  <Button
                    variant={selected.is_useful ? "default" : "outline"}
                    onClick={() =>
                      void updateSelected({ is_useful: !selected.is_useful })
                    }
                  >
                    <IconBookmark data-icon="inline-start" />
                    {selected.is_useful ? "Marked useful" : "Mark as useful"}
                  </Button>
                  {selected.difficulty ? (
                    <Badge variant="secondary">{selected.difficulty}</Badge>
                  ) : null}
                  {selected.importance_score ? (
                    <Badge variant="outline">
                      Importance {selected.importance_score}/10
                    </Badge>
                  ) : null}
                  {selected.category ? (
                    <Badge className="capitalize" variant="outline">
                      {selected.category}
                    </Badge>
                  ) : null}
                </CardFooter>
              </Card>

              <div className="grid gap-4 lg:grid-cols-2">
                <NotesPanel
                  key={selected.id}
                  clip={selected}
                  onSave={(notes) => updateSelected({ personal_notes: notes })}
                />
                <Card>
                  <CardHeader>
                    <CardTitle>Local AI analysis</CardTitle>
                    <CardDescription>
                      Phrases, terms and a speaking prompt from LM Studio.
                    </CardDescription>
                    <CardAction>
                      <Button
                        variant="outline"
                        disabled={busy !== null}
                        onClick={() => void runAnalysis()}
                      >
                        {busy === "analysis" ? (
                          <Spinner data-icon="inline-start" />
                        ) : (
                          <IconSparkles data-icon="inline-start" />
                        )}
                        {busy === "analysis" ? "Analyzing…" : "Analyze"}
                      </Button>
                    </CardAction>
                  </CardHeader>
                  <CardContent>
                    {analysis ? (
                      <AnalysisView analysis={analysis} />
                    ) : (
                      <EmptyAI text="Ask your local model to analyze this clip." />
                    )}
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Clip quiz</CardTitle>
                  <CardDescription>
                    12 questions generated by your local model.
                  </CardDescription>
                  <CardAction>
                    <Button
                      variant="outline"
                      disabled={busy !== null}
                      onClick={() => void runQuiz()}
                    >
                      {busy === "quiz" ? (
                        <Spinner data-icon="inline-start" />
                      ) : (
                        <IconBrain data-icon="inline-start" />
                      )}
                      {busy === "quiz" ? "Generating…" : "Generate quiz"}
                    </Button>
                  </CardAction>
                </CardHeader>
                <CardContent>
                  {quiz ? (
                    <QuizView quiz={quiz} />
                  ) : (
                    <EmptyAI text="Generate multiple choice, true/false, short answer and speaking prompts." />
                  )}
                </CardContent>
              </Card>
            </>
          ) : null}
        </div>
      </SidebarInset>
    </SidebarProvider>
  );
}

function NotesPanel({
  clip,
  onSave,
}: {
  clip: Clip;
  onSave: (notes: string) => Promise<void>;
}) {
  const [notes, setNotes] = useState(clip.personal_notes);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Personal notes</CardTitle>
        <CardDescription>
          Pronunciation cues, reusable sentences, or what you hear.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <FieldGroup>
          <Field>
            <FieldLabel className="sr-only" htmlFor={`clip-notes-${clip.id}`}>
              Personal notes
            </FieldLabel>
            <Textarea
              id={`clip-notes-${clip.id}`}
              className="min-h-44 resize-y"
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              onBlur={() => void onSave(notes)}
              placeholder="Write what you hear, pronunciation cues, or a sentence to reuse…"
            />
          </Field>
        </FieldGroup>
      </CardContent>
      <CardFooter className="text-xs text-muted-foreground">
        Saved automatically on blur.
      </CardFooter>
    </Card>
  );
}

function EmptyAI({ text }: { text: string }) {
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <IconBrain />
        </EmptyMedia>
        <EmptyTitle>Ready when you are</EmptyTitle>
        <EmptyDescription>
          {text} LM Studio is required for AI actions; existing playback and
          notes still work without it.
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}

function AnalysisView({ analysis }: { analysis: Analysis }) {
  return (
    <div className="flex flex-col gap-5 text-sm leading-6">
      <p>{analysis.why_useful}</p>
      {analysis.useful_phrases?.length ? (
        <section className="flex flex-col gap-2">
          <h3 className="font-heading font-medium">Useful phrases</h3>
          <div className="flex flex-wrap gap-2">
            {analysis.useful_phrases.map((phrase) => (
              <Badge variant="secondary" key={phrase}>
                {phrase}
              </Badge>
            ))}
          </div>
        </section>
      ) : null}
      {analysis.technical_terms?.length ? (
        <section className="flex flex-col gap-2">
          <h3 className="font-heading font-medium">Technical terms</h3>
          {analysis.technical_terms.map((item) => (
            <p key={item.term}>
              <strong>{item.term}:</strong> {item.simple_explanation}
            </p>
          ))}
        </section>
      ) : null}
      <Separator />
      <section className="flex flex-col gap-2">
        <h3 className="font-heading font-medium">Speaking prompt</h3>
        <p className="font-medium">{analysis.speaking_question}</p>
        <p className="text-muted-foreground">
          Model answer: {analysis.model_answer}
        </p>
      </section>
    </div>
  );
}

function QuizView({ quiz }: { quiz: Quiz }) {
  const groups: Array<[string, QuizItem[]]> = [
    ["Multiple choice", quiz.multiple_choice ?? []],
    ["True / false", quiz.true_false ?? []],
    ["Short answer", quiz.short_answer ?? []],
    ["Speaking prompts", quiz.speaking_prompts ?? []],
  ];

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {groups.map(([title, items]) => (
        <Card size="sm" key={title}>
          <CardHeader>
            <CardTitle>{title}</CardTitle>
          </CardHeader>
          <CardContent>
            <ol className="flex flex-col gap-5">
              {items.map((item, index) => (
                <li key={`${title}-${index}`} className="text-sm leading-6">
                  <p>
                    <span className="mr-2 text-xs font-medium text-muted-foreground">
                      {index + 1}.
                    </span>
                    {item.question}
                  </p>
                  {item.options ? (
                    <ul className="ml-6 mt-2 text-xs text-muted-foreground">
                      {item.options.map((option) => (
                        <li key={option}>{option}</li>
                      ))}
                    </ul>
                  ) : null}
                  <p className="ml-6 mt-2 text-xs text-primary">
                    Model answer: {String(item.model_answer)}
                  </p>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
