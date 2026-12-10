"use client";

import { Loader2, UploadCloud } from "lucide-react";
import { useCallback, useRef, useState } from "react";
import { useUploadDocument } from "@/hooks/queries";
import { cn } from "@/lib/utils";

const ACCEPT = ".pdf,.txt,.docx";
const MAX_MB = 50;

export function UploadZone() {
  const upload = useUploadDocument();
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [pending, setPending] = useState(0);

  const handle = useCallback(
    async (files: FileList | File[]) => {
      const list = Array.from(files);
      const errs: string[] = [];
      for (const f of list) {
        const ext = f.name.split(".").pop()?.toLowerCase() ?? "";
        if (!["pdf", "txt", "docx"].includes(ext)) errs.push(`${f.name}: unsupported type (PDF, TXT or DOCX only)`);
        else if (f.size > MAX_MB * 1024 * 1024) errs.push(`${f.name}: larger than ${MAX_MB} MB`);
        else {
          setPending((n) => n + 1);
          try {
            await upload.mutateAsync(f);
          } catch (e) {
            errs.push(`${f.name}: ${(e as Error).message}`);
          } finally {
            setPending((n) => n - 1);
          }
        }
      }
      setErrors(errs);
    },
    [upload],
  );

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          handle(e.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed bg-card px-6 py-10 text-center transition-colors",
          drag ? "border-primary bg-primary/5" : "hover:border-primary/50",
        )}
      >
        {pending > 0 ? <Loader2 className="h-7 w-7 animate-spin text-primary" /> : <UploadCloud className="h-7 w-7 text-primary" />}
        <p className="text-sm font-medium">{pending > 0 ? `Uploading ${pending} file${pending > 1 ? "s" : ""}…` : "Drag & drop financial documents, or click to browse"}</p>
        <p className="text-xs text-muted-foreground">Annual reports, earnings reports, statements — PDF, TXT, DOCX up to {MAX_MB} MB</p>
        <input ref={inputRef} type="file" accept={ACCEPT} multiple hidden onChange={(e) => e.target.files && handle(e.target.files)} />
      </div>
      {errors.length > 0 && (
        <ul className="mt-2 space-y-1 text-xs text-danger">
          {errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
