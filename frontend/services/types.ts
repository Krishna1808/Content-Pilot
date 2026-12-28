export interface BusinessDetails {
  color?: string; accent?: string; typography?: string;
  name: string;
  category: string;
  location: string;
  usp: string;
  goal: string;
  tone: string;
}

export interface TrendResearch {
  trends: string[];
  seasonal_vibes: string[];
  hashtags: string[];
  marketing_opportunities: string[];
}

export interface WebsitePage {
  page: string;
  text: string;
}

export interface MenuItem {
  category: string;
  item: string;
  price: number;
}

export interface ImagePlaceholder {
  id: string;
  description: string;
}

export interface SourcePack {
  business_name: string;
  category: string;
  location: string;
  website_pages: WebsitePage[];
  menu: MenuItem[];
  offers: string[];
  sample_captions: string[];
  image_placeholders: ImagePlaceholder[];
  trust_signals: string[];
}

export interface BusinessAnalysis {
  facts: string[];
  assumptions: string[];
  usp: string[];
  target_audience: string;
  brand_voice: string;
  opportunities: string[];
  gaps: string[];
}

export interface Strategy {
  objective: string;
  target_audience: string;
  content_pillars: string[];
  key_messages: string[];
  tone: string;
  ctas: string[];
  format_mix: {
    posts: number;
    reels: number;
  };
  justification: string;
}

export interface CalendarDay {
  day: number;
  format: "post" | "reel";
  topic: string;
  hook: string;
  content_idea: string;
  caption_direction: string;
  cta: string;
  business_insight: string;
}

export interface ContentPlan {
  days: CalendarDay[];
}

export interface PostAsset {
  history?: { image_file_path: string; caption: string; archived_at: string }[];
  approved?: boolean;
  review_issue?: string;
  creative_brief?: {headline:string; cta:string; layout:string; typography:string; color?:string; accent?:string};
  day: number;
  image_prompt: string;
  optimized_image_prompt?: string;
  image_file_path: string;
  caption: string;
  hashtags: string[];
}

export interface VideoScene {
  role?: string;
  start_sec?: number;
  scene: number;
  description: string;
  duration_sec: number;
  subtitle: string;
  image_prompt?: string;
}

export interface ReelAsset {
  visual_direction?: string;
  day: number;
  script: string;
  scene_plan: VideoScene[];
  voiceover_text: string;
  thumbnail_file_path?: string;
  video_file_path: string;
}

export interface ComplianceCheck {
  item: string;
  status: "pass" | "flag" | "warning" | "skipped";
  note: string;
}

export interface ReviewReport {
  status: "pending" | "manual" | "verified" | "failed";
  pending_days: number[];
  needs_integrity_check?: boolean;
  checks: ComplianceCheck[];
  unsupported_claims_flagged: string[];
  ready_for_export: boolean;
}

export interface SpendLogEntry {
  date: string;
  agent: string;
  tool: string;
  cost: string | number;
  running_total: string | number;
}

export interface ExecutionLogEntry {
  agent: string;
  status: "success" | "failed";
  message: string;
}

export interface CampaignSummary {
  id: string;
  name: string;
  created: string;
  brand: string;
  brand_id: string;
  status: string;
  posts: number;
  reels: number;
}

export interface AgentState {
  revision?: number;
  resume_stage?: string;
  stage_failure?: string;
  api_usage?: Record<string, {
    requests: number; retries: number; errors: number; elapsed_ms: number;
    last_status: number; tokens?: number; remaining_tokens?: number; remaining_requests?: number;
  }>;
  campaign_id?: string;
  campaign_name?: string;
  business_details: BusinessDetails;
  config: Record<string, unknown> & {
    settings?: { use_cache?: boolean; gemini_delay_sec?: number; llm_model?: string; llm_fallback_model?: string };
  };
  trend_research: TrendResearch | null;
  source_pack: SourcePack | null;
  business_analysis: BusinessAnalysis | null;
  strategy: Strategy | null;
  content_plan: ContentPlan | null;
  posts: PostAsset[] | null;
  reels: ReelAsset[] | null;
  review_report: ReviewReport | null;
  current_agent: string;
  next_agent: string;
  errors: string[];
  spend_log: SpendLogEntry[];
  execution_logs: ExecutionLogEntry[];
}

export interface CampaignStateResponse {
  status: "idle" | "running";
  state: AgentState;
}

export interface SpendLogResponseItem {
  Date: string;
  Agent: string;
  "Tool / API": string;
  "Cost (\u20b9)": string;
  "Running Total (\u20b9)": string;
}
