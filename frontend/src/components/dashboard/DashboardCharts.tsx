import { motion } from "framer-motion";
import type { DailyActivityPoint } from "@/types/api";

export function WorkspaceActivityChart({
  data,
}: {
  data: DailyActivityPoint[];
}) {
  const maxVal = Math.max(
    1,
    ...data.flatMap((d) => [d.uploads, d.ai_interactions])
  );

  if (data.length === 0) {
    return (
      <div className="flex h-40 items-center justify-center text-xs text-muted-foreground">
        No activity recorded in the last 7 days.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-end gap-4 text-[11px] text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm bg-primary" />
          Uploads
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm bg-cyanaccent" />
          AI Queries
        </span>
      </div>

      <div className="grid h-40 grid-cols-7 items-end gap-2 pt-2">
        {data.map((point, index) => {
          const uploadPct = Math.round((point.uploads / maxVal) * 100);
          const aiPct = Math.round((point.ai_interactions / maxVal) * 100);

          return (
            <div
              key={point.date}
              className="group flex h-full flex-col items-center justify-end gap-1.5"
              title={`${point.date}: ${point.uploads} uploads, ${point.ai_interactions} AI interactions`}
            >
              <div className="flex w-full flex-1 items-end justify-center gap-1">
                <div className="flex h-full w-2.5 items-end rounded-sm bg-muted/60">
                  <motion.div
                    initial={{ height: 0 }}
                    animate={{ height: `${Math.max(point.uploads > 0 ? 10 : 0, uploadPct)}%` }}
                    transition={{ duration: 0.45, delay: index * 0.04, ease: "easeOut" }}
                    className="w-full rounded-sm bg-primary"
                  />
                </div>
                <div className="flex h-full w-2.5 items-end rounded-sm bg-muted/60">
                  <motion.div
                    initial={{ height: 0 }}
                    animate={{ height: `${Math.max(point.ai_interactions > 0 ? 10 : 0, aiPct)}%` }}
                    transition={{ duration: 0.45, delay: index * 0.04 + 0.05, ease: "easeOut" }}
                    className="w-full rounded-sm bg-cyanaccent"
                  />
                </div>
              </div>
              <span className="font-mono text-[10px] text-muted-foreground group-hover:text-foreground">
                {point.label}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function CorpusDistributionBar({
  fileTypeBreakdown,
  statusBreakdown,
}: {
  fileTypeBreakdown: Record<string, number>;
  statusBreakdown: Record<string, number>;
}) {
  const pdfCount = fileTypeBreakdown.pdf ?? 0;
  const docxCount = fileTypeBreakdown.docx ?? 0;
  const totalTypes = Math.max(1, pdfCount + docxCount);
  const pdfPct = Math.round((pdfCount / totalTypes) * 100);
  const docxPct = pdfCount + docxCount > 0 ? 100 - pdfPct : 0;

  const ready = statusBreakdown.ready ?? 0;
  const processing = statusBreakdown.processing ?? 0;
  const failed = statusBreakdown.failed ?? 0;
  const totalStatus = Math.max(1, ready + processing + failed);

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-foreground">Format Mix</span>
          <span className="tabular-nums text-muted-foreground">
            {pdfCount} PDF • {docxCount} DOCX
          </span>
        </div>
        <div className="flex h-2 w-full overflow-hidden rounded-full bg-muted">
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${pdfPct}%` }}
            transition={{ duration: 0.5 }}
            className="h-full bg-primary"
          />
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${docxPct}%` }}
            transition={{ duration: 0.5, delay: 0.1 }}
            className="h-full bg-cyanaccent"
          />
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-foreground">Pipeline Health</span>
          <span className="tabular-nums text-muted-foreground">
            {ready} ready • {processing} active • {failed} failed
          </span>
        </div>
        <div className="flex h-2 w-full overflow-hidden rounded-full bg-muted">
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${(ready / totalStatus) * 100}%` }}
            transition={{ duration: 0.5 }}
            className="h-full bg-emerald-500"
          />
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${(processing / totalStatus) * 100}%` }}
            transition={{ duration: 0.5, delay: 0.1 }}
            className="h-full bg-cyanaccent"
          />
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${(failed / totalStatus) * 100}%` }}
            transition={{ duration: 0.5, delay: 0.2 }}
            className="h-full bg-destructive"
          />
        </div>
      </div>
    </div>
  );
}
