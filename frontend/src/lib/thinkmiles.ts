export type Role = "user" | "assistant";

export type Balances = Record<string, number>;

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

export type LoginRequest = {
  username: string;
  password: string;
};

export type RegisterRequest = {
  username: string;
  password: string;
  email?: string;
};

export type LoginResponse = {
  access_token: string;
  token_type: string;
  username: string;
};

// ---------------------------------------------------------------------------
// Optimization
// ---------------------------------------------------------------------------

export type OptimizeResultItem = {
  origin: string;
  destination: string;
  airline_name: string | null;
  airline_program: string | null;
  cabin_class: string | null;
  card_program: string;
  transfer_ratio: string | null;
  points_required: number;
  required_source_points: number;
  available_points: number;
  affordable: boolean;
  estimated_cash_price_usd: number | null;
  cents_per_point: number;
  seats_available: number | null;
  rank_score: number;
};

export type ExplainOptimization = {
  best_option_summary: string;
  why_it_was_chosen: string;
  backup_option: string;
  tradeoffs: string;
  transfer_path_summary: string;
};

// ---------------------------------------------------------------------------
// Agent API
// ---------------------------------------------------------------------------

export type AgentQueryRequest = {
  message: string;
  balances?: Balances;
  origin?: string;
  destination?: string;
  cabin_class?: string;
  limit?: number;
};

export type AgentQueryResponse = {
  interpreted_intent: string;
  tools_used: string[];
  intermediate_results: Record<string, unknown>;
  final_answer: string;
};

export type WhatIfRequest = {
  message: string;
  balances: Balances;
  origin: string;
  destination: string;
  cabin_class: string;
  limit?: number;
};

export type WhatIfResponse = {
  detected_scenario: Record<string, unknown>;
  modified_inputs: Record<string, unknown>;
  tools_used: string[];
  results: unknown;
  explanation: unknown;
};

export type AssistantPayload =
  | { kind: "agent_query"; data: AgentQueryResponse }
  | { kind: "what_if"; data: WhatIfResponse };

// ---------------------------------------------------------------------------
// Chatbot conversation
// ---------------------------------------------------------------------------

export type CardKey = "amex" | "chase" | "citi";

export const CARD_LABELS: Record<CardKey, string> = {
  amex: "American Express",
  chase: "Chase",
  citi: "Citi",
};

export const CARD_PROGRAM_MAP: Record<CardKey, string> = {
  amex: "Amex",
  chase: "Chase",
  citi: "Citi",
};

export const CARD_POINTS_LABEL: Record<CardKey, string> = {
  amex: "Membership Rewards points",
  chase: "Ultimate Rewards points",
  citi: "ThankYou points",
};

export const CABIN_OPTIONS = [
  { value: "economy", label: "Economy" },
  { value: "premium_economy", label: "Premium Economy" },
  { value: "business", label: "Business" },
  { value: "first", label: "First Class" },
] as const;

export type CabinValue = (typeof CABIN_OPTIONS)[number]["value"];

export type TravelData = {
  origin: string;
  destination: string;
  departDate: string;
  returnDate: string;
  cabin: CabinValue | "";
  selectedCards: CardKey[];
  miles: Partial<Record<CardKey, number>>;
};

export type ConvStep =
  | "greeting"
  | "collect_route"       // Ask origin + destination together
  | "collect_origin"      // Fallback: only destination known
  | "collect_destination" // Fallback: only origin known
  | "collect_depart_date"
  | "collect_return_date"
  | "collect_cabin"
  | "collect_cards"
  | "collect_miles_amex"
  | "collect_miles_chase"
  | "collect_miles_citi"
  | "searching"
  | "results"
  | "follow_up"
  | "retry_cabin";        // Re-pick cabin only, then jump straight to search

export type MsgKind = "text" | "cabin-select" | "card-select" | "results" | "error" | "rag" | "agent-trace";

export type RAGSource = {
  score: number;
  text: string;
  metadata: Record<string, string>;
};

export type ChatMsg = {
  id: string;
  role: "user" | "bot";
  kind: MsgKind;
  text: string;
  // For results messages
  items?: OptimizeResultItem[];
  explanation?: ExplainOptimization | null;
  // For paginated "show more" batches — index of first item in this batch
  rankOffset?: number;
  // For RAG messages
  sources?: RAGSource[];
};
