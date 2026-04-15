"use client";

import { useRef, useState } from "react";
import { IconBrandYoutube, IconUpload } from "@tabler/icons-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

interface ImportPanelProps {
  busy: boolean;
  onUpload: (file: File) => Promise<void>;
  onImport: (url: string) => Promise<void>;
}

export function ImportPanel({ busy, onUpload, onImport }: ImportPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [url, setUrl] = useState("");

  return (
    <section aria-labelledby="import-heading">
      <div className="mb-5 flex items-end justify-between gap-4">
        <div>
          <h1 id="import-heading" className="font-heading text-3xl font-medium tracking-tight md:text-4xl">
            Bring your next tech talk.
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">
            Upload a video or import one from YouTube. Transcription and practice stay on this machine.
          </p>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <IconUpload />
            <CardTitle>Upload local video</CardTitle>
            <CardDescription>MP4, MOV, MKV or WebM, up to the configured local limit.</CardDescription>
          </CardHeader>
          <CardContent>
            <Input
              ref={inputRef}
              className="sr-only"
              type="file"
              accept=".mp4,.mov,.mkv,.webm,video/mp4,video/quicktime,video/x-matroska,video/webm"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void onUpload(file);
                event.target.value = "";
              }}
            />
          </CardContent>
          <CardFooter>
            <Button className="w-full" disabled={busy} onClick={() => inputRef.current?.click()}>
              {busy ? <Spinner data-icon="inline-start" /> : <IconUpload data-icon="inline-start" />}
              {busy ? "Working…" : "Choose video"}
            </Button>
          </CardFooter>
        </Card>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!url.trim()) return;
            void onImport(url.trim()).then(() => setUrl(""));
          }}
        >
          <Card className="h-full">
            <CardHeader>
              <IconBrandYoutube />
              <CardTitle>Import from YouTube</CardTitle>
              <CardDescription>Downloaded locally with yt-dlp, then processed like an upload.</CardDescription>
            </CardHeader>
            <CardContent>
              <FieldGroup>
                <Field>
                  <FieldLabel className="sr-only" htmlFor="youtube-url">YouTube URL</FieldLabel>
                  <Input
                    id="youtube-url"
                    type="url"
                    value={url}
                    onChange={(event) => setUrl(event.target.value)}
                    placeholder="https://youtube.com/watch?v=…"
                    required
                  />
                </Field>
              </FieldGroup>
            </CardContent>
            <CardFooter>
              <Button className="w-full" disabled={busy || !url.trim()} type="submit">
                {busy ? <Spinner data-icon="inline-start" /> : <IconBrandYoutube data-icon="inline-start" />}
                {busy ? "Working…" : "Import"}
              </Button>
            </CardFooter>
          </Card>
        </form>
      </div>
    </section>
  );
}
