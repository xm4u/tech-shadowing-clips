import Link from "next/link";
import { IconWaveSine } from "@tabler/icons-react";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";

export function AppHeader() {
  return (
    <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80">
      <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between px-5 md:px-8">
        <Button asChild variant="ghost" className="h-auto px-1">
          <Link href="/" aria-label="Shadowing Clips home">
            <IconWaveSine data-icon="inline-start" />
            <span className="font-heading text-base font-medium tracking-tight">
              Shadowing Clips
            </span>
          </Link>
        </Button>
        <div className="flex items-center gap-2">
          <span className="hidden text-xs text-muted-foreground sm:block">
            Local-first listening practice
          </span>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
