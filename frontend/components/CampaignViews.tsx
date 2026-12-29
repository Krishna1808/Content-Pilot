import { ReviewBar } from "./Controls";
import { Schedule, ReelEditor } from "./Planning";
import { StrategyInsights } from "./Insights";
import Image from "next/image";
import { CreativeStudio } from "./CreativeStudio";
import { Home, templates } from "./Workspace";
import React, { useState, useEffect, useRef } from "react";
import { getExportUrl } from "../services/api";
import { motion, AnimatePresence } from "framer-motion";
import {
  IndianRupee,
  Sparkles,
  CheckCircle,
  FileText,
  Copy,
  Check,
  Play,
  RotateCcw,
  AlertTriangle,
  Coffee,
  Download,
  Search,
  MapPin,
  Target,
  Smile,
  X,
} from "lucide-react";
import {
  AgentState,
  Strategy,
  SpendLogEntry,
} from "../services/types";
import { getAssetUrl } from "../services/api";

export interface ArchivedCampaign {
  id: string;
  name: string;
  date: string;
  goal: string;
  tone: string;
  reach: string;
  cost: string;
  pillars: string[];
}

// Reusable copy tooltip button
const CopyButton: React.FC<{ text: string }> = ({ text }) => {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };
  return (
    <button
      onClick={handleCopy}
      className="p-2 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] text-[var(--muted)] hover:text-[var(--ink)] hover:bg-[var(--ink)]/5 hover:scale-105 active:scale-95 transition-all duration-200"
      title="Copy to clipboard"
    >
      {copied ? (
        <Check className="w-4 h-4 text-emerald-600" />
      ) : (
        <Copy className="w-4 h-4" />
      )}
    </button>
  );
};

// Campaign Export Helper (Markdown file generation)
const exportCampaignStrategy = (state: AgentState) => {
  let doc = `# Content Pilot — Campaign Strategy Package\n\n`;
  doc += `## 1. Brand Guidelines & Business Specs\n`;
  doc += `- **Brand Name**: ${state.business_details.name || "Content Pilot"}\n`;
  doc += `- **Category**: ${state.business_details.category}\n`;
  doc += `- **Location**: ${state.business_details.location}\n`;
  doc += `- **Unique Selling Proposition**: ${state.business_details.usp}\n`;
  doc += `- **Campaign Goal**: ${state.business_details.goal}\n`;
  doc += `- **Tone Suffix**: ${state.business_details.tone}\n\n`;

  if (strategyDetail(state)) {
    const s = state.strategy!;
    doc += `## 2. Marketing Blueprints\n`;
    doc += `- **Campaign Objective**: ${s.objective}\n`;
    doc += `- **Target Audience Segments**: ${s.target_audience}\n`;
    doc += `- **Tone Selection**: ${s.tone}\n`;
    doc += `- **Content Pillars**: ${s.content_pillars?.join(", ")}\n`;
    doc += `- **Strategy Justification**: ${s.justification}\n\n`;
  }

  if (state.content_plan?.days) {
    doc += `## 3. Sequential 7-Day Calendar Schedule\n\n`;
    state.content_plan.days.forEach((day) => {
      doc += `### Day ${day.day} — ${day.format.toUpperCase()}\n`;
      doc += `- **Topic**: ${day.topic}\n`;
      doc += `- **Content Idea**: ${day.content_idea}\n`;
      doc += `- **CTA Target**: ${day.cta}\n\n`;
    });
  }

  const blob = new Blob([doc], { type: "text/markdown;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", "content_pilot_campaign_strategy.md");
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

// Build and trigger a single ZIP containing all images, reels, and strategy
const downloadCampaignZip = async (
  state: AgentState,
  setProgress: (msg: string | null) => void,
): Promise<void> => {
  if (!state.review_report?.ready_for_export) return;
  setProgress("Preparing ZIP…");
  try {
    const response = await fetch(getExportUrl(state), { cache: "no-store" });
    if (!response.ok) {
      const problem = await response.json().catch(() => null);
      throw new Error(typeof problem?.detail === "string" ? problem.detail :
        "Campaign export unavailable. Check review flags and media files.");
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await response.blob());
    link.download =
      (state.business_details.name || "Campaign") + "_Campaign_Pack.zip";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (error) {
    window.alert(error instanceof Error ? error.message : "Download failed");
  } finally {
    setProgress(null);
  }
};

const strategyDetail = (state: AgentState): boolean => {
  return state.strategy !== null;
};

/* ==========================================
   1. DASHBOARD VIEW (Rebuilt Cinematic storytelling)
   ========================================== */
export const DashboardView: React.FC<{
  state: AgentState;
  status: "idle" | "running";
  onNavigate: (tab: string) => void;
  draftKey: string;
  archivedCampaigns: ArchivedCampaign[];
}> = ({ state, status, onNavigate, draftKey, archivedCampaigns }) => {
  const [selectedArchive, setSelectedArchive] =
    useState<ArchivedCampaign | null>(null);
  const [zipProgress, setZipProgress] = useState<string | null>(null);
  const totalCost = state.spend_log.reduce(
    (acc, curr) => acc + Number(curr.cost || 0),
    0,
  );
  return (
    <>
      <Home
        draftKey={draftKey}
        state={state}
        running={status === "running"}
        go={onNavigate}
        cost={totalCost}
      />
      {state.strategy && (
        <div className="actions">
          <button onClick={() => exportCampaignStrategy(state)}>
            Export strategy
          </button>
          {state.review_report?.ready_for_export && (
            <button
              disabled={!!zipProgress || !state.review_report?.ready_for_export}
              onClick={() => downloadCampaignZip(state, setZipProgress)}
            >
              {zipProgress || "Download campaign ZIP"}
            </button>
          )}
        </div>
      )}
      {!!archivedCampaigns.length && (
        <>
          <h2>Previous campaigns</h2>
          {archivedCampaigns.map((a) => (
            <button
              className="archive"
              key={a.id}
              onClick={() => setSelectedArchive(a)}
            >
              {a.name} · {a.date}
            </button>
          ))}
        </>
      )}
      <AnimatePresence>
        {selectedArchive && (
          <div className="fixed inset-0 bg-[var(--ink)]/25 backdrop-blur-sm flex items-center justify-center p-4 z-50">
            <motion.div
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }}
              className="bg-[var(--panel)] border border-[var(--muted)]/10 rounded-3xl p-6 max-w-lg w-full space-y-6 shadow-xl relative text-left"
            >
              <button
                onClick={() => setSelectedArchive(null)}
                className="absolute top-4 right-4 p-1.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] text-[var(--muted)] hover:text-[var(--ink)] transition-all"
              >
                <X className="w-4 h-4" />
              </button>

              <div className="space-y-1">
                <span className="text-xs font-bold uppercase tracking-widest text-[var(--accent)] font-mono">
                  {selectedArchive.date}
                </span>
                <h3 className="font-sans text-xl font-bold text-[var(--ink)]">
                  {selectedArchive.name}
                </h3>
              </div>

              <div className="space-y-4 text-xs leading-relaxed font-medium text-[var(--muted)]">
                <div className="space-y-0.5">
                  <span className="text-xs font-bold uppercase tracking-wider text-[var(--ink)] block">
                    Campaign Goal
                  </span>
                  <p className="text-[var(--muted)]">{selectedArchive.goal}</p>
                </div>
                <div className="space-y-0.5">
                  <span className="text-xs font-bold uppercase tracking-wider text-[var(--ink)] block">
                    Brand Voice Tone
                  </span>
                  <p className="text-[var(--muted)] capitalize">
                    {selectedArchive.tone}
                  </p>
                </div>
                <div className="space-y-1">
                  <span className="text-xs font-bold uppercase tracking-wider text-[var(--ink)] block">
                    Content Pillars Utilized
                  </span>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {selectedArchive.pillars.map((pil, idx) => (
                      <span
                        key={idx}
                        className="bg-[var(--canvas)] border border-[var(--muted)]/8 text-[var(--ink)] px-2.5 py-0.5 rounded-full text-xs font-semibold"
                      >
                        {pil}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex justify-between items-center border-t border-[var(--muted)]/10 pt-4 text-xs font-semibold">
                <div className="space-y-0.5">
                  <span className="text-xs font-bold text-[var(--muted)] uppercase tracking-wider block">
                    Performance
                  </span>
                  <span className="text-[var(--ink)] font-bold">
                    {selectedArchive.reach}
                  </span>
                </div>
                <div className="space-y-0.5 text-right">
                  <span className="text-xs font-bold text-[var(--muted)] uppercase tracking-wider block">
                    Ledger Cost
                  </span>
                  <span className="text-[var(--accent)] font-bold font-mono">
                    {selectedArchive.cost}
                  </span>
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </>
  );
};

/* ==========================================
   2. CAMPAIGN STUDIO (Generate campaign view with steps)
   ========================================== */
export const GenerateCampaignView: React.FC<{
  state: AgentState;
  status: "idle" | "running";
  draftKey: string;
  brand?: import("./BrandKit").Brand;
  online: boolean;
  onTrigger: (
    prompt: string,
    name: string,
    tone: string,
    audience: string,
  ) => void;
  onNavigate: (tab: string) => void;
  onReset: () => void;
}> = ({
  state,
  status,
  draftKey,
  brand,
  online,
  onTrigger,
  onNavigate,
  onReset,
}) => {
  const [draft, setDraft] = useState<Record<string, string>>(() =>
    JSON.parse(sessionStorage.getItem(draftKey) || "{}"),
  );
  const {
    prompt = "",
    campaignName = "",
    audience = brand?.audience || "",
    tone = brand?.tone || "",
  } = draft;
  function change(fields: Record<string, string>) {
    const next = { ...draft, ...fields };
    sessionStorage.setItem(draftKey, JSON.stringify(next));
    setDraft(next);
  }
  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!online || !prompt.trim()) return;
    onTrigger(
      [prompt, audience && "Audience: " + audience, tone && "Tone: " + tone]
        .filter(Boolean)
        .join("\n"),
      campaignName.trim() || "Untitled Campaign",
      tone,
      audience,
    );
  }
  const EXAMPLES = templates;
  return (
    <div className="max-w-3xl space-y-8 animate-fade-in pb-16 text-left">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[var(--muted)]/8 pb-4">
        <div>
          <h2 className="font-sans text-3xl font-bold tracking-tight text-[var(--ink)]">
            AI Campaign Brief
          </h2>
          <p className="text-xs text-[var(--muted)] mt-1">
            Draft a seven-day plan. You’ll review the strategy before generating
            five posts and two reels.
          </p>
        </div>

        {(state.strategy || state.posts) && status === "idle" && (
          <button
            onClick={onReset}
            className="self-start sm:self-auto px-4 py-2 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-xs font-bold text-rose-600 transition-all flex items-center gap-1.5 shrink-0"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Save & start new
          </button>
        )}
      </div>

      <div className="notice">
        Brief profile · {brand?.name || "Brew & Bloom (demo)"}{" "}
        <button onClick={() => onNavigate("brands")}>Change brand</button>
      </div>
      <AnimatePresence mode="wait">
        {status === "running" ? (
          <motion.div
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            className="p-10 rounded-3xl border border-[var(--muted)]/10 bg-[var(--panel)] text-center space-y-6 shadow-sm"
          >
            <div className="flex justify-center">
              <div className="w-14 h-14 rounded-full border border-[var(--accent)]/30 border-t-[var(--ink)] animate-spin" />
            </div>
            <div className="space-y-2">
              <h3 className="font-sans font-bold text-lg text-[var(--ink)]">
                Analyzing Brief & Launching agents...
              </h3>
              <p className="text-xs text-[var(--muted)] max-w-md mx-auto leading-relaxed font-medium">
                Parsing campaign parameters, conducting trend research, and
                generating strategy pillars. This will complete in 15-30
                seconds.
              </p>
            </div>

            {state.current_agent && state.current_agent !== "None" && (
              <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[var(--canvas)] border border-[var(--muted)]/8 text-xs font-bold text-[var(--ink)]">
                <span className="w-1.5 h-1.5 rounded-full bg-[var(--greenish)] animate-pulse" />
                Active Agent: {state.current_agent}
              </div>
            )}
          </motion.div>
        ) : state.strategy ? (
          <motion.div
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            className="space-y-8"
          >
            {/* Active Campaign Parameters */}
            <div className="p-6 rounded-3xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-5 shadow-sm text-left">
              <div className="flex items-center justify-between border-b border-[var(--muted)]/10 pb-3">
                <div>
                  <h3 className="font-sans font-bold text-lg text-[var(--ink)]">
                    {campaignName || "Active Campaign"}
                  </h3>
                  <p className="text-xs text-[var(--muted)] font-semibold mt-0.5">
                    Campaign Parameters Decided
                  </p>
                </div>
                <span className="text-xs font-bold uppercase tracking-wider text-[var(--greenish)] bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full">
                  Decided Specs
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs leading-relaxed">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-[var(--ink)] font-bold">
                    <Coffee className="w-4 h-4 text-[var(--accent)]" />
                    <span>Campaign brand</span>
                  </div>
                  <p className="text-[var(--muted)] font-medium pl-6">
                    {state.business_details.name || "Content Pilot"}
                  </p>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-[var(--ink)] font-bold">
                    <MapPin className="w-4 h-4 text-[var(--accent)]" />
                    <span>Location specs</span>
                  </div>
                  <p className="text-[var(--muted)] font-medium pl-6">
                    {state.business_details.location}
                  </p>
                </div>

                <div className="space-y-1 md:col-span-2 border-t border-[var(--muted)]/5 pt-3">
                  <div className="flex items-center gap-2 text-[var(--ink)] font-bold">
                    <Target className="w-4 h-4 text-[var(--accent)]" />
                    <span>Campaign Details & Extraction Goal</span>
                  </div>
                  <p className="text-[var(--muted)] font-medium pl-6 whitespace-pre-wrap">
                    {state.business_details.goal}
                  </p>
                </div>

                <div className="space-y-1 md:col-span-2 border-t border-[var(--muted)]/5 pt-3">
                  <div className="flex items-center gap-2 text-[var(--ink)] font-bold">
                    <Sparkles className="w-4 h-4 text-[var(--accent)]" />
                    <span>Static Value Proposition (USP)</span>
                  </div>
                  <p className="text-[var(--muted)] font-medium pl-6 italic">
                    &ldquo;{state.business_details.usp}&rdquo;
                  </p>
                </div>

                <div className="space-y-1 border-t border-[var(--muted)]/5 pt-3">
                  <div className="flex items-center gap-2 text-[var(--ink)] font-bold">
                    <Smile className="w-4 h-4 text-[var(--accent)]" />
                    <span>Brand Tone</span>
                  </div>
                  <p className="text-[var(--muted)] font-medium pl-6 capitalize">
                    {state.business_details.tone}
                  </p>
                </div>
              </div>

              <div className="pt-4 border-t border-[var(--muted)]/10 flex gap-3">
                <button
                  onClick={() => onNavigate("strategy")}
                  className="px-5 py-3 rounded-xl bg-[var(--ink)] text-[var(--canvas)] hover:bg-[var(--muted)] text-xs font-bold transition-all shadow-md shadow-[var(--ink)]/10"
                >
                  Review Strategy Blueprint
                </button>
                <button
                  onClick={onReset}
                  className="px-5 py-3 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-xs font-bold text-rose-600 transition-all"
                >
                  Save & start new
                </button>
              </div>
            </div>
          </motion.div>
        ) : (
          <motion.form
            onSubmit={handleSubmit}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="space-y-8"
          >
            {/* ChatGPT / Notion AI style card container */}
            <div className="p-8 rounded-3xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-6 shadow-sm relative">
              <div className="fields">
                <label>
                  Target audience
                  <input
                    value={audience}
                    onChange={(e) => change({ audience: e.target.value })}
                    placeholder="Who should this reach?"
                  />
                </label>
                <label>
                  Brand voice
                  <input
                    value={tone}
                    onChange={(e) => change({ tone: e.target.value })}
                    placeholder="e.g. Bold and playful"
                  />
                </label>
              </div>
              <div className="space-y-2">
                <label
                  className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]"
                  htmlFor="campaignName"
                >
                  Campaign Name
                </label>
                <input
                  type="text"
                  id="campaignName"
                  value={campaignName}
                  onChange={(e) => change({ campaignName: e.target.value })}
                  placeholder="e.g. Summer collection launch"
                  className="w-full px-5 py-3.5 rounded-2xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-sm text-[var(--ink)] font-semibold placeholder:text-[var(--muted)]/40"
                />
              </div>

              <div className="space-y-2">
                <label
                  className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]"
                  htmlFor="prompt"
                >
                  Campaign Brief
                </label>
                <textarea
                  id="prompt"
                  value={prompt}
                  onChange={(e) => change({ prompt: e.target.value })}
                  placeholder="Describe the campaign parameters (products, discounts, goals, target demographics)..."
                  rows={5}
                  className="w-full px-5 py-4 rounded-2xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-sm text-[var(--ink)] leading-relaxed font-semibold placeholder:text-[var(--muted)]/50 resize-none shadow-inner animate-fade-in"
                  required
                />
              </div>

              <button
                type="submit"
                disabled={!online || !prompt.trim()}
                className="w-full py-4 rounded-2xl bg-[var(--ink)] text-[var(--canvas)] hover:bg-[var(--muted)] text-xs font-bold transition-all flex items-center justify-center gap-2 shadow-md shadow-[var(--ink)]/10 animate-fade-in"
              >
                <Play className="w-4 h-4 fill-[var(--canvas)]" />
                {online ? "Generate strategy" : "Connect backend to generate"}
              </button>
            </div>

            {/* Helper Examples */}
            <div className="space-y-3">
              <span className="text-xs font-bold uppercase tracking-wider text-[var(--muted)] block">
                Or Try An Example Prompt:
              </span>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {EXAMPLES.map((ex, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => {
                      change({ prompt: ex.text, campaignName: ex.label });
                    }}
                    className="p-5 rounded-2xl border border-[var(--muted)]/8 bg-[var(--panel)] text-left space-y-2 hover:border-[var(--accent)]/30 hover:scale-[1.01] active:scale-99 transition-all duration-300 shadow-sm"
                  >
                    <h4 className="font-sans font-bold text-xs text-[var(--ink)]">
                      {ex.label}
                    </h4>
                    <p className="text-xs text-[var(--muted)] line-clamp-3 leading-relaxed font-medium">
                      {ex.text}
                    </p>
                  </button>
                ))}
              </div>
            </div>
          </motion.form>
        )}
      </AnimatePresence>
    </div>
  );
};

/* ==========================================
   3. STRATEGY WORKSPACE (Strategy Gate)
   ========================================== */
export const StrategyGateView: React.FC<{
  state: AgentState;
  status: "idle" | "running";
  onApprove: (strategy: Strategy) => void;
  onNavigate: (tab: string) => void;
}> = ({ state, status, onApprove, onNavigate }) => {
  const strategy = state.strategy;
  const research = state.trend_research;
  const audit = state.business_analysis;

  const [objective, setObjective] = useState(strategy?.objective || "");
  const [tone, setTone] = useState(strategy?.tone || "");
  const [pillarsInput, setPillarsInput] = useState(
    strategy?.content_pillars.join(", ") || "",
  );
  const initializedRef = useRef<string | null>(null);

  useEffect(() => {
    if (strategy) {
      const sig = `${strategy.objective || ""}|${strategy.tone || ""}|${(strategy.content_pillars || []).join(",")}`;
      if (initializedRef.current !== sig) {
        setObjective(strategy.objective || "");
        setTone(strategy.tone || "");
        setPillarsInput(strategy.content_pillars.join(", ") || "");
        initializedRef.current = sig;
      }
    } else {
      initializedRef.current = null;
    }
  }, [strategy]);

  if (!strategy) {
    return (
      <div className="p-8 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] text-center space-y-4 max-w-md mx-auto my-12 shadow-sm animate-fade-in">
        <AlertTriangle className="w-8 h-8 text-[var(--accent)] mx-auto animate-pulse" />
        <h3 className="font-sans font-bold text-lg text-[var(--ink)]">
          No Strategy Formulated
        </h3>
        <p className="text-xs text-[var(--muted)]">
          Run Phase 1 agents first in the Campaign Studio.
        </p>
        <button
          onClick={() => onNavigate("generate")}
          className="px-4.5 py-2.5 rounded-xl bg-[var(--ink)] text-[var(--canvas)] text-xs font-bold transition-all"
        >
          Open Studio
        </button>
      </div>
    );
  }

  const handleApprove = (e: React.FormEvent) => {
    e.preventDefault();
    const updatedStrategy: Strategy = {
      ...strategy,
      objective,
      tone,
      content_pillars: pillarsInput
        .split(",")
        .map((p) => p.trim())
        .filter(Boolean),
    };
    onApprove(updatedStrategy);
  };

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div>
        <h2 className="font-sans text-3xl font-bold tracking-tight text-[var(--ink)]">
          🚦 Human-in-the-Loop Checkpoint
        </h2>
        <p className="text-xs text-[var(--muted)] mt-1">
          Review audited facts, customize content pillars, and trigger assets
          generation.
        </p>
      </div>
      <StrategyInsights state={state} />

      <AnimatePresence mode="wait">
        {status === "running" ? (
          <motion.div
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            className="p-8 rounded-3xl border border-[var(--muted)]/10 bg-[var(--panel)] text-center space-y-6 shadow-sm max-w-xl mx-auto"
          >
            <div className="flex justify-center">
              <div className="w-14 h-14 rounded-full border border-[var(--accent)]/30 border-t-[var(--ink)] animate-spin" />
            </div>
            <div className="space-y-2">
              <h3 className="font-sans font-bold text-xl text-[var(--ink)]">
                Generating Media Deliverables...
              </h3>
              <p className="text-xs text-[var(--muted)] leading-relaxed font-medium">
                Preparing post images and compiling vertical MP4 reels. Follow
                progress in AI activity.
              </p>
            </div>
          </motion.div>
        ) : (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="grid grid-cols-1 lg:grid-cols-3 gap-8"
          >
            {/* Audited facts list */}
            <div className="lg:col-span-1 space-y-6">
              {research && (
                <div className="p-6 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-4 shadow-sm">
                  <h3 className="font-sans font-bold text-[var(--ink)] border-b border-[var(--canvas)] pb-2 text-xs uppercase tracking-wider font-semibold">
                    Audited Trends
                  </h3>
                  <div className="space-y-3 text-xs leading-relaxed">
                    <div>
                      <span className="font-bold text-[var(--ink)] block mb-0.5">
                        Scraped Keywords
                      </span>
                      <p className="text-[var(--muted)] font-semibold">
                        {research.trends?.join(", ") || "None"}
                      </p>
                    </div>
                    <div>
                      <span className="font-bold text-[var(--ink)] block mb-0.5">
                        Vibe Markers
                      </span>
                      <p className="text-[var(--muted)] font-semibold">
                        {research.seasonal_vibes?.join(", ") || "None"}
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {audit && (
                <div className="p-6 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-4 shadow-sm">
                  <h3 className="font-sans font-bold text-[var(--ink)] border-b border-[var(--canvas)] pb-2 text-xs uppercase tracking-wider font-semibold">
                    Audited Facts
                  </h3>
                  <div className="space-y-4 text-xs leading-relaxed">
                    <ul className="list-disc pl-4 space-y-1.5 text-[var(--muted)] font-semibold">
                      {audit.facts
                        ?.slice(0, 3)
                        .map((f, idx) => <li key={idx}>{f}</li>)}
                    </ul>
                  </div>
                </div>
              )}
            </div>

            {/* Customization values */}
            <form
              onSubmit={handleApprove}
              className="lg:col-span-2 p-6 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-6 shadow-sm"
            >
              <div className="flex items-center justify-between border-b border-[var(--canvas)] pb-4">
                <h3 className="font-sans font-bold text-xl text-[var(--ink)]">
                  Refine Strategy
                </h3>
                {state.posts && (
                  <span className="text-xs font-bold bg-emerald-50 border border-emerald-250 text-[var(--greenish)] px-3 py-1 rounded-full flex items-center gap-1">
                    <CheckCircle className="w-3.5 h-3.5" /> Approved
                  </span>
                )}
              </div>

              <div className="space-y-5">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                    Campaign Objective
                  </label>
                  <input
                    type="text"
                    value={objective}
                    onChange={(e) => setObjective(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-xs text-[var(--ink)] font-semibold disabled:opacity-50"
                    required
                    disabled={!!state.posts}
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                    Tone & Style
                  </label>
                  <input
                    type="text"
                    value={tone}
                    onChange={(e) => setTone(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-xs text-[var(--ink)] font-semibold disabled:opacity-50"
                    required
                    disabled={!!state.posts}
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                    Content Pillars (comma separated)
                  </label>
                  <input
                    type="text"
                    value={pillarsInput}
                    onChange={(e) => setPillarsInput(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-xs text-[var(--ink)] font-semibold disabled:opacity-50"
                    required
                    disabled={!!state.posts}
                  />
                </div>
              </div>

              <div className="pt-2">
                {state.posts ? (
                  <div className="space-y-3">
                    <div className="p-4 rounded-xl border border-emerald-100 bg-emerald-50 text-xs font-bold text-[var(--greenish)] flex items-center gap-2.5">
                      <CheckCircle className="w-5 h-5 shrink-0" />
                      <span>View campaign media and drafts.</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => onNavigate("posts")}
                      className="w-full py-3 rounded-xl bg-[var(--ink)] text-[var(--canvas)] hover:bg-[var(--muted)] text-xs font-bold transition-all"
                    >
                      Browse Deliverables
                    </button>
                  </div>
                ) : (
                  <button
                    type="submit"
                    className="w-full py-3.5 rounded-xl bg-[var(--ink)] text-[var(--canvas)] hover:bg-[var(--muted)] text-xs font-bold transition-all shadow-md shadow-[var(--ink)]/10"
                  >
                    <Check className="w-4 h-4 text-[var(--canvas)]" />
                    Approve Strategy & Compile Media (Phase 2)
                  </button>
                )}
              </div>
            </form>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

/* ==========================================
   4. CONTENT CALENDAR (Weekly Planner)
   ========================================== */
export const ContentCalendarView: React.FC<{
  state: AgentState;
  onChange: (state: AgentState) => void;
}> = ({ state, onChange }) => {
  const days = state.content_plan?.days || [];
  const posts = state.posts || [];
  const reels = state.reels || [];
  const [sessionBuster] = useState(() => Date.now());

  if (days.length === 0) {
    return (
      <div className="p-8 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] text-center space-y-4 max-w-md mx-auto my-12 shadow-sm animate-fade-in">
        <AlertTriangle className="w-8 h-8 text-[var(--accent)] mx-auto animate-pulse" />
        <h3 className="font-sans font-bold text-lg text-[var(--ink)]">
          No Calendar Scheduled
        </h3>
        <p className="text-xs text-[var(--muted)]">
          Content is scheduled in Phase 2. Open Strategy gate first.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div>
        <h2 className="font-sans text-3xl font-bold tracking-tight text-[var(--ink)]">
          Content Calendar
        </h2>
        <p className="text-xs text-[var(--muted)] mt-1">
          Exactly 5 Feed posts and 2 reels structured sequentially across a
          7-day layout.
        </p>
      </div>

      <Schedule state={state} onChange={onChange} />
      <div className="space-y-6 max-w-5xl mx-auto">
        {days.map((day, idx) => {
          const post =
            day.format === "post" ? posts.find((p) => p.day === day.day) : null;
          const reel =
            day.format === "reel" ? reels.find((r) => r.day === day.day) : null;

          return (
            <div
              key={idx}
              className="p-8 rounded-3xl border border-[var(--muted)]/10 bg-[var(--panel)] grid grid-cols-1 md:grid-cols-5 gap-8 shadow-sm hover:border-[var(--accent)]/30 transition-all duration-300 relative group overflow-hidden"
            >
              {/* Media Preview (2 Columns for larger display) */}
              <div className="md:col-span-2 flex flex-col justify-center">
                {post ? (
                  <div className="relative aspect-[4/5] rounded-2xl overflow-hidden bg-[var(--canvas)] border border-[var(--muted)]/10 shadow-md w-full">
                    <Image unoptimized width={1080} height={1350}
                      src={`${getAssetUrl(post.image_file_path)}?t=${sessionBuster}`}
                      alt={`Day ${day.day} post`}
                      className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-103"
                    />
                  </div>
                ) : reel ? (
                  <div className="relative aspect-[9/16] rounded-2xl overflow-hidden bg-black border border-[var(--muted)]/10 shadow-md flex items-center justify-center w-full">
                    <video
                      src={getAssetUrl(reel.video_file_path)}
                      className="w-full h-full object-cover"
                      preload="metadata"
                      controls
                      playsInline
                    />
                  </div>
                ) : (
                  <div className="aspect-[4/5] rounded-2xl border border-dashed border-[var(--muted)]/12 bg-[var(--canvas)] flex flex-col items-center justify-center p-6 text-center w-full">
                    <span className="text-xs font-bold uppercase tracking-wider text-[var(--muted)] animate-pulse">
                      Compiling Visuals...
                    </span>
                  </div>
                )}
              </div>

              {/* Text specifications (3 Columns) */}
              <div className="md:col-span-3 flex flex-col justify-between space-y-5">
                <div className="space-y-4">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-[var(--ink)] bg-[var(--canvas)] border border-[var(--muted)]/10 px-3 py-1 rounded-xl shadow-inner font-mono">
                      DAY {day.day}
                    </span>
                    <span
                      className={`text-xs font-bold px-2.5 py-0.5 rounded-full border uppercase tracking-wider font-mono ${
                        day.format === "reel"
                          ? "bg-amber-50 text-[var(--accent)] border-[var(--accent)]/30"
                          : "bg-[var(--canvas)] text-[var(--ink)] border-[var(--muted)]/10"
                      }`}
                    >
                      {day.format}
                    </span>
                  </div>

                  <div className="space-y-2">
                    <h3 className="font-sans text-2xl font-bold text-[var(--ink)] leading-tight">
                      {day.topic}
                    </h3>
                    <p className="text-xs text-[var(--muted)] leading-relaxed font-semibold">
                      {day.content_idea}
                    </p>
                  </div>

                  {/* Dynamic Caption / Script Display */}
                  {post && post.caption && (
                    <div className="p-4.5 rounded-2xl bg-[var(--ink)]/5 border border-[var(--muted)]/5 space-y-2">
                      <span className="text-xs font-bold uppercase tracking-widest text-[var(--muted)] block">
                        Generated Instagram Caption
                      </span>
                      <p className="text-xs text-[var(--ink)] leading-relaxed font-medium">
                        {post.caption}
                      </p>
                      {post.hashtags && post.hashtags.length > 0 && (
                        <p className="text-xs text-[var(--accent)] font-mono font-bold leading-normal">
                          {post.hashtags.join(" ")}
                        </p>
                      )}
                    </div>
                  )}

                  {reel && reel.script && (
                    <div className="p-4.5 rounded-2xl bg-[var(--accent)]/5 border border-[var(--accent)]/12 space-y-2">
                      <span className="text-xs font-bold uppercase tracking-widest text-[var(--accent)] block">
                        Generated Reel Script & Plan
                      </span>
                      <p className="text-xs text-[var(--ink)] leading-relaxed font-medium whitespace-pre-wrap italic">
                        &ldquo;{reel.script}&rdquo;
                      </p>
                      {reel.voiceover_text && (
                        <div className="border-t border-[var(--accent)]/15 pt-2 mt-2">
                          <span className="text-xs font-bold uppercase tracking-widest text-[var(--muted)] block">
                            Voiceover Narration
                          </span>
                          <p className="text-xs text-[var(--muted)] leading-relaxed font-medium">
                            {reel.voiceover_text}
                          </p>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="text-xs font-semibold pt-2">
                    <span className="font-bold text-[var(--ink)]">
                      CTA Target:{" "}
                    </span>
                    <span className="text-[var(--muted)] italic">
                      &ldquo;{day.cta}&rdquo;
                    </span>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* ==========================================
   5. MEDIA GALLERY (Unified Masonry Layout)
   ========================================== */
export const AssetGalleryView: React.FC<{
  state: AgentState;
  onChange: (state: AgentState) => void;
}> = ({ state, onChange }) => {
  const [filter, setFilter] = useState<"all" | "posts" | "reels">("all");
  const posts = state.posts || [];
  const reels = state.reels || [];
  const [sessionBuster] = useState(() => Date.now());

  if (posts.length === 0 && reels.length === 0) {
    return (
      <div className="p-8 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] text-center space-y-4 max-w-md mx-auto my-12 shadow-sm animate-fade-in">
        <AlertTriangle className="w-8 h-8 text-[var(--accent)] mx-auto animate-pulse" />
        <h3 className="font-sans font-bold text-lg text-[var(--ink)]">
          No Media Compiled Yet
        </h3>
        <p className="text-xs text-[var(--muted)]">
          Images and video files are generated during Phase 2. Run Strategy
          checkpoint first.
        </p>
      </div>
    );
  }

  // Filter list
  const showPosts = filter === "all" || filter === "posts";
  const showReels = filter === "all" || filter === "reels";

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[var(--muted)]/8 pb-4">
        <div>
          <h2 className="font-sans text-3xl font-bold tracking-tight text-[var(--ink)]">
            Creative Studio
          </h2>
          <p className="text-xs text-[var(--muted)] mt-1">
            Edit a post, review its design and download the finished artwork.
          </p>
        </div>

        {/* Filter Pill selectors */}
        <div className="flex items-center gap-1.5 p-1 rounded-xl bg-[var(--ink)]/5 border border-[var(--ink)]/8 text-xs font-bold">
          <button
            onClick={() => setFilter("all")}
            className={`px-3 py-1.5 rounded-lg transition-all ${filter === "all" ? "bg-[var(--ink)] text-[var(--canvas)]" : "text-[var(--muted)] hover:text-[var(--ink)]"}`}
          >
            All Items
          </button>
          <button
            onClick={() => setFilter("posts")}
            className={`px-3 py-1.5 rounded-lg transition-all ${filter === "posts" ? "bg-[var(--ink)] text-[var(--canvas)]" : "text-[var(--muted)] hover:text-[var(--ink)]"}`}
          >
            Feed Posts
          </button>
          <button
            onClick={() => setFilter("reels")}
            className={`px-3 py-1.5 rounded-lg transition-all ${filter === "reels" ? "bg-[var(--ink)] text-[var(--canvas)]" : "text-[var(--muted)] hover:text-[var(--ink)]"}`}
          >
            Video Reels
          </button>
        </div>
      </div>

      <ReviewBar state={state} onChange={onChange} />
      {/* Masonry Columns */}
      <div className="columns-1 md:columns-2 gap-6 space-y-6">
        {/* Posts */}
        {showPosts &&
          posts.map((post) => {
            const imgUrl = `${getAssetUrl(post.image_file_path)}?t=${sessionBuster}`;
            return (
              <div
                key={post.image_file_path}
                className="break-inside-avoid p-5 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-4 shadow-sm hover:border-[var(--accent)]/30 transition-all duration-300 mb-6"
              >
                <div className="relative aspect-[4/5] rounded-xl overflow-hidden bg-[var(--canvas)] border border-[var(--muted)]/10 shadow-inner">
                  <Image unoptimized width={1080} height={1350}
                    src={imgUrl}
                    alt="Post"
                    className="w-full h-full object-cover"
                  />
                  <span className="absolute top-2 left-2 bg-[var(--ink)]/90 text-[var(--canvas)] font-bold text-[8px] px-2.5 py-0.5 rounded-full uppercase tracking-wider font-mono">
                    DAY {post.day} POST
                  </span>
                </div>

                <div className="space-y-3">
                  <p className="text-xs text-[var(--ink)] font-semibold leading-relaxed">
                    {post.caption}
                  </p>
                  <div className="flex items-center justify-between border-t border-[var(--muted)]/8 pt-3">
                    <span className="text-xs font-bold text-[var(--muted)] font-mono leading-none">
                      {post.locked ? "LOCKED" : post.approved ? "APPROVED" : post.feedback === "rejected" ? "REJECTED" : "POST IMAGE"}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <CopyButton text={post.caption} />
                    </div>
                  </div>
                  {state.review_report && <CreativeStudio post={post} state={state} onChange={onChange} />}
                </div>
              </div>
            );
          })}

        {/* Reels */}
        {showReels &&
          reels.map((reel, idx) => {
            const videoUrl = getAssetUrl(reel.video_file_path);
            return (
              <div
                key={`reel-${idx}`}
                className="break-inside-avoid p-5 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-4 shadow-sm hover:border-[var(--accent)]/30 transition-all duration-300 mb-6"
              >
                <div className="relative aspect-[9/16] rounded-xl overflow-hidden bg-black border border-[var(--muted)]/10 shadow-inner">
                  {/* Autoplay on hover */}
                  <video
                    src={videoUrl}
                    poster={reel.thumbnail_file_path ? getAssetUrl(reel.thumbnail_file_path) : undefined}
                    preload="metadata"
                    loop
                    muted
                    controls
                    playsInline
                    className="w-full h-full object-cover"
                  />
                  <span className="absolute top-2 left-2 bg-[var(--accent)] text-[var(--ink)] font-bold text-[8px] px-2 py-0.5 rounded-full uppercase tracking-wider font-mono shadow-sm">
                    DAY {reel.day} REEL
                  </span>
                </div>

                <div className="space-y-3">
                  <p className="text-xs text-[var(--ink)] font-semibold leading-relaxed">
                    {reel.voiceover_text}
                  </p>
                  <ReviewBar state={state} onChange={onChange} reel={reel}/>
                  {!reel.locked && <ReelEditor key={reel.video_file_path} state={state} reel={reel} onChange={onChange} />}
                  {reel.scene_plan?.some(scene => scene.role) && (
                    <details className="rounded-xl bg-[var(--canvas)] p-4 text-xs">
                      <summary className="cursor-pointer font-bold">Reel storyboard · {reel.scene_plan.length} shots</summary>
                      <p className="my-3 leading-relaxed text-[var(--muted)]">{reel.visual_direction}</p>
                      <ol className="space-y-3">
                        {reel.scene_plan.map(scene => (
                          <li key={scene.scene} className="border-t border-current/10 pt-2">
                            <strong>{scene.role}</strong>
                            <span className="ml-3 tabular-nums">{(scene.start_sec ?? 0).toFixed(1)}–{((scene.start_sec ?? 0) + scene.duration_sec).toFixed(1)}s</span>
                            {!!scene.product_names?.length && <p>Brand photos · {scene.product_names.join(" + ")}</p>}
                        <p className="mt-1 leading-relaxed">{scene.description || scene.image_prompt}</p>
                            {["Hook", "Action"].includes(scene.role ?? "") && <p className="mt-1 font-semibold">{scene.subtitle}</p>}
                          </li>
                        ))}
                      </ol>
                    </details>
                  )}
                  <div className="flex items-center justify-between border-t border-[var(--muted)]/8 pt-3">
                    <span className="text-xs font-bold text-[var(--muted)] font-mono leading-none">
                      MP4 REEL
                    </span>
                    <div className="flex items-center gap-1.5">
                      {reel.thumbnail_file_path && (
                        <a className="text-xs font-semibold underline" href={getAssetUrl(reel.thumbnail_file_path) + "?download=true"}>
                          Download cover
                        </a>
                      )}
                      <CopyButton text={reel.voiceover_text} />
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
      </div>
    </div>
  );
};

// Map old signature for fallback router
export const ReelGalleryView = AssetGalleryView;

/* ==========================================
   6. CAMPAIGN HISTORY & LEDGER (SpendHistoryView)
   ========================================== */
export const SpendHistoryView: React.FC<{
  state: AgentState;
  spendLogs: SpendLogEntry[];
}> = ({ state, spendLogs }) => {
  const [search, setSearch] = useState<string>("");
  const [zipProgress, setZipProgress] = useState<string | null>(null);
  const totalCost = state.billing?.estimate_inr;
  const reports = state.review_report;

  // Filter logs based on search string
  const filteredLogs = spendLogs.filter(
    (log) =>
      log.agent.toLowerCase().includes(search.toLowerCase()) ||
      log.tool.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div className="border-b border-[var(--muted)]/8 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="font-sans text-3xl font-bold tracking-tight text-[var(--ink)]">
            Campaign History & Ledger
          </h2>
          <p className="text-xs text-[var(--muted)] mt-1">
            Search previous ledger runs, check transaction spend, and inspect
            compliance reports.
          </p>
        </div>

        {/* Global Export inside History panel */}
        {reports !== null && (
          <div className="flex gap-2">
            <button
              onClick={() => exportCampaignStrategy(state)}
              className="inline-flex items-center gap-1.5 px-4.5 py-2.5 rounded-xl border border-[var(--accent)]/40 text-[var(--accent)] hover:bg-[var(--accent)]/5 text-xs font-bold transition-all"
            >
              <FileText className="w-4 h-4" />
              <span>Export strategy</span>
            </button>
            <button
              onClick={() => downloadCampaignZip(state, setZipProgress)}
              disabled={!!zipProgress || !state.review_report?.ready_for_export}
              className="inline-flex items-center gap-1.5 px-4.5 py-2.5 rounded-xl border border-[var(--greenish)]/40 text-[var(--greenish)] hover:bg-[var(--greenish)]/5 text-xs font-bold transition-all disabled:opacity-60 disabled:cursor-wait"
            >
              <Download className="w-4 h-4" />
              <span>
                {reports.ready_for_export
                  ? (zipProgress ?? "Export Campaign ZIP")
                  : "Export blocked"}
              </span>
            </button>
          </div>
        )}
      </div>

      {state.api_usage && Object.keys(state.api_usage).length > 0 && (
        <section className="rounded-2xl border border-current/10 p-5 space-y-3 bg-[var(--panel)]">
          <h3 className="font-bold">Campaign API usage</h3>
          <p className="text-xs text-[var(--muted)]">
            Includes retries. Estimates use configured rates for successful calls. Unpriced services are excluded. Remaining limits are snapshots from the last provider response.
            A dash means the provider did not report a value. These figures are not a bill.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left whitespace-nowrap">
              <thead><tr>{["Service", "Calls", "Retries", "Errors", "Tokens", "Calls left", "Tokens left", "Last response", "Estimated INR"].map(h =>
                <th className="p-2" key={h}>{h}</th>)}</tr></thead>
              <tbody>{Object.entries(state.api_usage).map(([name, row]) => (
                <tr key={name} className="border-t border-current/10">
                  <th className="p-2">{name}</th>
                  {[row.requests, row.retries, row.errors, row.tokens, row.remaining_requests,
                    row.remaining_tokens, row.last_status || "Network error",state.billing?.by_service[name] ?? "Unknown"].map((value, i) =>
                    <td className="p-2 tabular-nums" key={i}>{value ?? "—"}</td>)}
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
      )}

      {/* Search Input bar */}
      <div className="relative max-w-md">
        <span className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none">
          <Search className="w-4 h-4 text-[var(--muted)]" />
        </span>
        <input
          type="text"
          placeholder="Search by agent name or LLM tool..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--panel)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-xs text-[var(--ink)] font-semibold"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Compliance Reports Checklist */}
        <div className="p-6 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-4 shadow-sm">
          <h3 className="font-sans font-bold text-lg text-[var(--ink)] border-b border-[var(--canvas)] pb-2">
            Compliance Checklists
          </h3>

          {reports ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between text-xs font-semibold">
                <span className="font-bold uppercase tracking-wider text-[var(--muted)]">
                  Readiness:
                </span>
                <span
                  className={`font-bold px-3 py-1 rounded-full text-xs border ${
                    reports.ready_for_export
                      ? "bg-emerald-50 text-[#059669] border-[#059669]/30"
                      : "bg-rose-50 text-[#DC2626] border-rose-200"
                  }`}
                >
                  {{ verified: "Approved for export", manual: "Manual review required",
                pending: "Awaiting approval", failed: "Validation failed" }[reports.status]}
                </span>
              </div>

              <div className="space-y-2">
                {reports.checks?.map((check, i) => (
                  <div
                    key={i}
                    className="flex justify-between items-start text-xs p-3 rounded-lg bg-[var(--canvas)] border border-[var(--muted)]/10"
                  >
                    <div className="space-y-0.5">
                      <span className="font-bold text-[var(--ink)] block">
                        {check.item}
                      </span>
                      <p className="text-[var(--muted)] leading-relaxed font-medium">
                        {check.note}
                      </p>
                    </div>
                    <span
                      className={`font-bold text-[8px] px-1.5 py-0.5 rounded uppercase font-mono border ${
                        check.status === "pass"
                          ? "text-[var(--greenish)] bg-emerald-50/50 border-emerald-200"
                          : check.status === "flag"
                          ? "text-rose-600 bg-rose-50/50 border-rose-200"
                          : "text-amber-800 bg-amber-50 border-amber-200"
                      }`}
                    >
                      {check.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-[var(--muted)] italic">
              No review checklist generated yet. Execute Phase 2 to compile
              assets.
            </p>
          )}
        </div>

        {/* Ledger run history lists */}
        <div className="p-6 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] shadow-sm flex flex-col justify-between">
          <div className="space-y-4">
            <h3 className="font-sans font-bold text-lg text-[var(--ink)] border-b border-[var(--canvas)] pb-2">
              Paid API Spend Ledger
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-[var(--muted)]/10 text-[var(--muted)]">
                    <th className="py-2.5 font-bold uppercase tracking-wider text-xs">
                      Agent
                    </th>
                    <th className="py-2.5 font-bold uppercase tracking-wider text-xs">
                      Tool/API
                    </th>
                    <th className="py-2.5 font-bold uppercase tracking-wider text-xs text-right">
                      Cost (₹)
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filteredLogs.map((log, i) => (
                    <tr
                      key={i}
                      className="border-b border-[var(--canvas)] text-[var(--muted)] hover:text-[var(--ink)] transition-colors"
                    >
                      <td className="py-3 font-semibold text-[var(--ink)]">
                        {log.agent}
                      </td>
                      <td className="py-3 font-mono text-xs">{log.tool}</td>
                      <td className="py-3 text-right font-semibold font-mono">
                        {Number(log.cost)>0?"₹"+Number(log.cost).toFixed(2):"Unreported"}
                      </td>
                    </tr>
                  ))}
                  {filteredLogs.length === 0 && (
                    <tr>
                      <td
                        colSpan={3}
                        className="py-6 text-center text-[var(--muted)] italic"
                      >
                        No transactions match search parameter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[var(--canvas)] border border-[var(--muted)]/10 flex items-center justify-between mt-4">
            <span className="text-xs font-bold text-[var(--ink)]">
              Estimated API cost · excludes unpriced usage
            </span>
            <span className="font-sans text-lg font-bold text-[var(--accent)] flex items-center gap-0.5">
              <IndianRupee className="w-4 h-4" />
              {totalCost==null?"Unknown":totalCost.toFixed(4)}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};

/* ==========================================
   7. STUDIO SETTINGS (SettingsView)
   ========================================== */
export const SettingsView: React.FC<{
  config: AgentState["config"];
  onSave: (config: AgentState["config"]) => void;
}> = ({ config, onSave }) => {
  const [useCache, setUseCache] = useState(config.settings?.use_cache ?? true);
  const [delaySec, setDelaySec] = useState(
    config.settings?.gemini_delay_sec ?? 3.0,
  );
  const [llmModel, setLlmModel] = useState(
    config.settings?.llm_model ?? "gemini-2.0-flash",
  );
  const [fallbackModel, setFallbackModel] = useState(
    config.settings?.llm_fallback_model ?? "gemini-1.5-flash",
  );

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    const updatedConfig = {
      ...config,
      settings: {
        ...config.settings,
        use_cache: useCache,
        gemini_delay_sec: Number(delaySec),
        llm_model: llmModel,
        llm_fallback_model: fallbackModel,
      },
    };
    onSave(updatedConfig);
  };

  return (
    <div className="max-w-2xl space-y-8 animate-fade-in pb-16 text-left">
      <div>
        <h2 className="font-sans text-3xl font-bold tracking-tight text-[var(--ink)]">
          Studio Configuration
        </h2>
        <p className="text-xs text-[var(--muted)] mt-1">
          Adjust LLM models, SQLite cached queries, and anti-throttling delay
          settings.
        </p>
      </div>

      <form
        onSubmit={handleSave}
        className="p-8 rounded-3xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-6 shadow-sm"
      >
        <h3 className="font-sans font-bold text-xl text-[var(--ink)] border-b border-[var(--canvas)] pb-3">
          Pipeline Controls
        </h3>

        <div className="space-y-5">
          <div className="space-y-1.5">
            <label className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
              Primary LLM Orchestrator
            </label>
            <input
              type="text"
              value={llmModel}
              onChange={(e) => setLlmModel(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-xs text-[var(--ink)] font-semibold"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
              Fallback LLM Orchestrator
            </label>
            <input
              type="text"
              value={fallbackModel}
              onChange={(e) => setFallbackModel(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-xs text-[var(--ink)] font-semibold"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
              Stagger Request Delay (seconds)
            </label>
            <input
              type="number"
              step="0.5"
              value={delaySec}
              onChange={(e) => setDelaySec(Number(e.target.value))}
              className="w-full px-4 py-2.5 rounded-xl border border-[var(--muted)]/10 bg-[var(--canvas)] focus:outline-none focus:border-[var(--accent)] focus:ring-1 focus:ring-[var(--accent)]/20 text-xs text-[var(--ink)] font-semibold"
              required
            />
            <span className="text-xs text-[var(--muted)] leading-normal block font-medium">
              Spaces out API requests to prevent triggering free tier RPM
              limits.
            </span>
          </div>

          <div className="flex items-center gap-3 pt-2">
            <input
              type="checkbox"
              id="useCache"
              checked={useCache}
              onChange={(e) => setUseCache(e.target.checked)}
              className="w-4.5 h-4.5 rounded border-[var(--muted)]/10 bg-[var(--canvas)] text-[var(--ink)] focus:ring-[var(--accent)] cursor-pointer"
            />
            <label
              htmlFor="useCache"
              className="text-xs font-bold text-[var(--muted)] cursor-pointer"
            >
              Enable SQLite Response Cache
            </label>
          </div>
        </div>

        <div className="pt-2">
          <button
            type="submit"
            className="w-full py-3 rounded-xl bg-[var(--ink)] text-[var(--canvas)] hover:bg-[var(--muted)] text-xs font-bold transition-all"
          >
            Save Configuration Changes
          </button>
        </div>
      </form>
    </div>
  );
};
