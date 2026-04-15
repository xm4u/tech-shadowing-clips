import { IconCircleCheck, IconClock, IconDownload, IconLoader2, IconX } from "@tabler/icons-react";
import type { VideoStatus } from "@/lib/types";
import { Badge } from "@/components/ui/badge";

const labels: Record<VideoStatus, string> = {
  uploaded: "Ready to process",
  downloading: "Downloading",
  processing: "Processing",
  transcribed: "Transcribed",
  failed: "Failed",
};

export function StatusBadge({ status }: { status: VideoStatus }) {
  const Icon = {
    uploaded: IconClock,
    downloading: IconDownload,
    processing: IconLoader2,
    transcribed: IconCircleCheck,
    failed: IconX,
  }[status];

  return (
    <Badge variant={status === "failed" ? "destructive" : status === "transcribed" ? "default" : "secondary"}>
      <Icon className={status === "processing" ? "animate-spin" : undefined} />
      {labels[status]}
    </Badge>
  );
}
