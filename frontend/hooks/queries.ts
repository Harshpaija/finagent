"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";

const IN_FLIGHT = ["Uploading", "Processing", "Chunking", "Embedding", "Indexing"];

export function useDocuments(search?: string) {
  return useQuery({
    queryKey: ["documents", search ?? ""],
    queryFn: () => api.documents(search),
    // poll while any document is still being processed
    refetchInterval: (q) => (q.state.data?.some((d) => IN_FLIGHT.includes(d.processing_status)) ? 2000 : false),
  });
}

export function useUploadDocument() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (file: File) => api.uploadDocument(file), onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }) });
}

export function useDeleteDocument() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: string) => api.deleteDocument(id), onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }) });
}

export function useConversations() {
  return useQuery({ queryKey: ["conversations"], queryFn: api.conversations });
}

export function useDeleteConversation() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (id: string) => api.deleteConversation(id), onSuccess: () => qc.invalidateQueries({ queryKey: ["conversations"] }) });
}

export function useEvaluationSummary() {
  return useQuery({ queryKey: ["evaluations", "summary"], queryFn: api.evaluationSummary });
}

export function useRunEvaluation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { system: string; limit?: number }) => api.runEvaluation(v.system, v.limit),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["evaluations"] }),
  });
}

export function useAnalytics() {
  return useQuery({ queryKey: ["analytics"], queryFn: api.analytics });
}
