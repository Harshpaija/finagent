"use client";

import { Search } from "lucide-react";
import { useState } from "react";
import { DocumentTable } from "@/components/documents/document-table";
import { UploadZone } from "@/components/documents/upload-zone";
import { PageHeader } from "@/components/layout/page-header";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocuments } from "@/hooks/queries";

export default function DocumentsPage() {
  const [search, setSearch] = useState("");
  const { data, isLoading, error } = useDocuments(search || undefined);

  return (
    <>
      <PageHeader title="Documents" description="Upload and manage the financial documents the agents can search." />
      <div className="space-y-5 p-8">
        <UploadZone />
        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input className="pl-9" placeholder="Search documents" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        {isLoading ? <Skeleton className="h-40" /> : error ? <p className="text-sm text-danger">{(error as Error).message}</p> : <DocumentTable docs={data ?? []} />}
      </div>
    </>
  );
}
