export interface User {
  id: string;
  email: string;
  created_at: string;
}

export type DocStatus = "Uploading" | "Processing" | "Chunking" | "Embedding" | "Indexing" | "Ready" | "Failed";

export interface DocumentItem {
  id: string;
  filename: string;
  file_type: string;
  file_size: number;
  page_count: number;
  processing_status: DocStatus;
  error_message: string | null;
  doc_metadata: Record<string, unknown>;
  created_at: string;
}

export interface Citation {
  index: number;
  document_id: string;
  document: string;
  page: number;
  content: string;
  score: number;
}

export interface CalculationResult {
  label: string;
  operation: string;
  formula?: string;
  inputs: Record<string, number | number[]>;
  result?: number;
  unit?: string;
  error?: string;
  verified_inputs?: boolean;
  sources: { index: number; document: string; page: number; text: string }[];
}

export interface VerificationResult {
  verified: boolean;
  confidence: number;
  unsupported_claims: string[];
  calculation_errors: string[];
  citation_errors: string[];
  recommendation: "PASS" | "FAIL";
  signals?: Record<string, number | null>;
}

export interface AgentStep {
  agent: string;
  status: "running" | "completed" | "failed";
  detail: string;
  latency_ms?: number;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  created_at?: string;
  feedback?: "up" | "down" | null;
  streaming?: boolean;
  workflow?: AgentStep[];
  calculations?: CalculationResult[];
  verification?: VerificationResult;
  error?: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export type StreamEvent =
  | { type: "conversation"; conversation_id: string }
  | ({ type: "agent_status" } & AgentStep)
  | { type: "token"; content: string }
  | { type: "citations"; citations: Citation[] }
  | { type: "calculation"; results: CalculationResult[] }
  | { type: "verification"; result: VerificationResult }
  | { type: "done"; answer: string; iterations: number; latency_ms: number; tokens: number; message_id?: string }
  | { type: "error"; message: string };

export interface EvalMetrics {
  faithfulness: number | null;
  relevance: number | null;
  context_precision: number | null;
  context_recall: number | null;
  citation_accuracy: number | null;
  calc_accuracy: number | null;
  hallucination_rate: number | null;
  avg_latency: number | null;
  avg_tokens: number | null;
  n: number;
}

export interface EvalRun {
  run_id: string;
  created_at: string;
  systems: Record<string, EvalMetrics>;
}

export interface EvalSummary {
  runs: EvalRun[];
  latest: EvalRun | null;
}

export interface Analytics {
  totals: { documents: number; conversations: number; messages: number; queries: number };
  avg_latency_ms: number | null;
  agent_stats: { agent: string; count: number; avg_latency_ms: number }[];
  daily_queries: { date: string; count: number }[];
  token_usage: { date: string; tokens: number }[];
  document_status: Record<string, number>;
}
