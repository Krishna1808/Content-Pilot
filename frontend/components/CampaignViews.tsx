import React, { useState, useEffect, useRef, useCallback } from "react";
import JSZip from "jszip";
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
  ArrowRight,
  Eye,
  Download,
  Calendar,
  Layers,
  ChevronDown,
  Activity,
  Sliders,
  TrendingUp,
  Cpu,
  Search,
  CheckSquare,
  ShieldCheck,
  ToggleLeft,
  MapPin,
  Target,
  Smile,
  Archive,
  X
} from "lucide-react";
import { 
  AgentState, 
  BusinessDetails, 
  Strategy, 
  CalendarDay,
  PostAsset,
  ReelAsset,
  SpendLogEntry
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
      className="p-2 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] text-[#8D735E] hover:text-[#3E3027] hover:bg-[#3E3027]/5 hover:scale-105 active:scale-95 transition-all duration-200"
      title="Copy to clipboard"
    >
      {copied ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
    </button>
  );
};

// Campaign Export Helper (Markdown file generation)
const exportCampaignStrategy = (state: AgentState) => {
  let doc = `# Brew & Bloom Café — Campaign Strategy Package\n\n`;
  doc += `## 1. Brand Guidelines & Business Specs\n`;
  doc += `- **Brand Name**: ${state.business_details.name || "Brew & Bloom Café"}\n`;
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
    state.content_plan.days.forEach(day => {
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
  link.setAttribute("download", "brew_and_bloom_campaign_strategy.md");
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

// Build and trigger a single ZIP containing all images, reels, and strategy
const downloadCampaignZip = async (
  state: AgentState,
  setProgress: (msg: string | null) => void
): Promise<void> => {
  const zip = new JSZip();
  const campaignName = state.business_details?.name?.replace(/\s+/g, "_") || "Campaign";

  setProgress("Collecting assets…");

  // 1. Strategy Markdown (inline build)
  let strategyDoc = `# ${state.business_details?.name || "Campaign"} — Campaign Strategy Package\n\n`;
  strategyDoc += `## 1. Brand Guidelines & Business Specs\n`;
  strategyDoc += `- **Brand Name**: ${state.business_details?.name || "Brew & Bloom Café"}\n`;
  strategyDoc += `- **Category**: ${state.business_details?.category || ""}\n`;
  strategyDoc += `- **Location**: ${state.business_details?.location || ""}\n`;
  strategyDoc += `- **USP**: ${state.business_details?.usp || ""}\n`;
  strategyDoc += `- **Campaign Goal**: ${state.business_details?.goal || ""}\n`;
  strategyDoc += `- **Tone**: ${state.business_details?.tone || ""}\n\n`;
  if (state.strategy) {
    const s = state.strategy;
    strategyDoc += `## 2. Marketing Blueprints\n`;
    strategyDoc += `- **Objective**: ${s.objective}\n`;
    strategyDoc += `- **Target Audience**: ${s.target_audience}\n`;
    strategyDoc += `- **Tone Selection**: ${s.tone}\n`;
    strategyDoc += `- **Content Pillars**: ${s.content_pillars?.join(", ")}\n`;
    strategyDoc += `- **Justification**: ${s.justification}\n\n`;
  }
  if (state.content_plan?.days) {
    strategyDoc += `## 3. 7-Day Content Calendar\n\n`;
    state.content_plan.days.forEach((day) => {
      strategyDoc += `### Day ${day.day} — ${day.format?.toUpperCase()}\n`;
      strategyDoc += `- **Topic**: ${day.topic}\n`;
      strategyDoc += `- **Content Idea**: ${day.content_idea}\n`;
      strategyDoc += `- **CTA**: ${day.cta}\n\n`;
    });
  }
  zip.file("strategy.md", strategyDoc);


  // 2. Images folder
  if (state.posts && state.posts.length > 0) {
    const imgFolder = zip.folder("images");
    let done = 0;
    await Promise.all(
      state.posts.map(async (post) => {
        try {
          const url = getAssetUrl(post.image_file_path);
          const res = await fetch(url);
          if (res.ok) {
            const blob = await res.blob();
            imgFolder!.file(`day_${post.day}_post.png`, blob);
          }
        } catch {}
        done++;
        setProgress(`Zipping images… ${done}/${state.posts!.length}`);
      })
    );
  }

  // 3. Reels folder
  if (state.reels && state.reels.length > 0) {
    const reelFolder = zip.folder("reels");
    let done = 0;
    await Promise.all(
      state.reels.map(async (reel) => {
        try {
          const url = getAssetUrl(reel.video_file_path);
          const res = await fetch(url);
          if (res.ok) {
            const blob = await res.blob();
            reelFolder!.file(`day_${reel.day}_reel.mp4`, blob);
          }
        } catch {}
        done++;
        setProgress(`Zipping reels… ${done}/${state.reels!.length}`);
      })
    );
  }

  setProgress("Compressing bundle…");
  const zipBlob = await zip.generateAsync({ type: "blob", compression: "DEFLATE" });

  // Trigger single download
  const link = document.createElement("a");
  link.href = URL.createObjectURL(zipBlob);
  link.download = `${campaignName}_Campaign_Pack.zip`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(link.href);
  setProgress(null);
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
  archivedCampaigns: ArchivedCampaign[];
}> = ({ state, status, onNavigate, archivedCampaigns }) => {
  const [selectedArchive, setSelectedArchive] = useState<ArchivedCampaign | null>(null);
  const [zipProgress, setZipProgress] = useState<string | null>(null);
  const totalCost = state.spend_log.reduce((acc, curr) => acc + Number(curr.cost || 0), 0);
  const completedAgents = state.execution_logs.filter(log => log.status === "success").length;

  const isPipelineComplete = state.review_report !== null;

  // Percentage for circular gauge — force 100% when pipeline is fully complete
  const totalAgents = Math.max(state.execution_logs.length, 1);
  const progressPercent = isPipelineComplete
    ? 100
    : Math.min(Math.round((completedAgents / totalAgents) * 100), 99);

  return (
    <div className="space-y-12 animate-fade-in pb-16 text-left">
      {/* Cinematic Hero */}
      <div className="relative rounded-3xl border border-[#5F4B3C]/8 bg-gradient-to-br from-[#FDFBF7] to-[#FAF8F5] p-8 shadow-sm overflow-hidden flex flex-col md:flex-row gap-8 items-center">
        <div className="absolute top-0 right-0 w-80 h-80 bg-[#C5A880]/5 rounded-full blur-3xl pointer-events-none" />
        
        {/* Generated brewing asset visual */}
        <div className="w-full md:w-60 h-44 rounded-2xl overflow-hidden shrink-0 border border-[#5F4B3C]/10 shadow-md relative group bg-stone-100">
          <img 
            src="/coffee_brewing.png" 
            alt="Artisan coffee brewing setup at Brew & Bloom Café"
            className="w-full h-full object-cover transition-transform duration-700 group-hover:scale-103"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-[#1F1611]/30 to-transparent" />
        </div>

        {/* Hero description */}
        <div className="flex-1 space-y-3 text-left">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#3E3027]/5 border border-[#3E3027]/8 text-[9px] font-bold uppercase tracking-wider text-[#C5A880]">
            <Coffee className="w-3.5 h-3.5" />
            <span>Brew & Bloom sanctuary studio</span>
          </div>
          
          <h2 className="font-serif text-3xl md:text-4xl font-semibold tracking-tight text-[#3E3027] leading-tight">
            Crafting digital essence with the precision of a master barista.
          </h2>
          
          <p className="text-xs text-[#8D735E] leading-relaxed max-w-2xl font-medium">
            Welcome to your branding cockpit. Below lies the state of your seasonal launch plan, managed by eight specialized agents.
          </p>

          <div className="pt-2 flex flex-wrap gap-3">
            {!state.strategy ? (
              <button 
                onClick={() => onNavigate("generate")}
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-[#3E3027] hover:bg-[#5F4B3C] text-[#FAF8F5] text-xs font-bold transition-all shadow-lg shadow-[#3E3027]/12 hover:scale-[1.01]"
              >
                <span>Enter Campaign Studio</span>
                <ArrowRight className="w-4 h-4 text-[#C5A880]" />
              </button>
            ) : !state.posts ? (
              <button 
                onClick={() => onNavigate("strategy")}
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-[#C5A880] hover:bg-[#B89047] text-[#3E3027] text-xs font-bold transition-all shadow-md shadow-[#C5A880]/10"
              >
                <span>Tweak Formulated Strategy</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            ) : (
              <div className="flex flex-wrap gap-3">
                <button 
                  onClick={() => onNavigate("calendar")}
                  className="px-5 py-3 rounded-xl border border-[#5F4B3C]/12 hover:bg-[#3E3027]/5 text-xs font-bold text-[#3E3027] transition-all"
                >
                  Inspect Schedule
                </button>
                <button 
                  onClick={() => onNavigate("posts")}
                  className="px-5 py-3 rounded-xl bg-[#3E3027] hover:bg-[#5F4B3C] text-[#FAF8F5] text-xs font-bold transition-all shadow-md shadow-[#3E3027]/12"
                >
                  Browse Creative Feed
                </button>
              </div>
            )}

            {/* Campaign Package Export options */}
            {isPipelineComplete && (
              <div className="flex gap-2">
                <button 
                  onClick={() => exportCampaignStrategy(state)}
                  className="inline-flex items-center gap-1.5 px-5 py-3 rounded-xl border border-[#C5A880]/40 text-[#B89047] hover:bg-[#C5A880]/5 text-xs font-bold transition-all"
                  title="Download strategy Markdown"
                >
                  <FileText className="w-4 h-4" />
                  <span>Download Strategy</span>
                </button>
                <button 
                  onClick={() => downloadCampaignZip(state, setZipProgress)}
                  disabled={!!zipProgress}
                  className="inline-flex items-center gap-1.5 px-5 py-3 rounded-xl border border-[#5C6F59]/40 text-[#5C6F59] hover:bg-[#5C6F59]/5 text-xs font-bold transition-all disabled:opacity-60 disabled:cursor-wait"
                  title="Download all images & reels as ZIP"
                >
                  <Download className="w-4 h-4" />
                  <span>{zipProgress ?? "Download Campaign ZIP"}</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Rebuilt circular stats & metric cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
        
        {/* Compilation progress Circular Gauge */}
        <div className="p-6 rounded-3xl border border-[#5F4B3C]/8 bg-[#FDFBF7] shadow-sm flex items-center justify-between gap-6">
          <div className="space-y-1.5 text-left">
            <span className="text-[10px] font-bold uppercase tracking-widest text-[#8D735E]">Pipeline Progress</span>
            <h4 className="font-serif text-xl font-bold text-[#3E3027]">Agent Orchestrator</h4>
            <p className="text-[10px] text-[#8D735E] font-semibold leading-relaxed">
              {isPipelineComplete ? "All modules complete ✓" : `${totalAgents - completedAgents} agent${totalAgents - completedAgents !== 1 ? "s" : ""} queued`}
            </p>
          </div>
          
          {/* Circular SVG progress */}
          <div className="relative w-20 h-20 shrink-0">
            <svg className="w-full h-full transform -rotate-90" viewBox="0 0 36 36">
              <path
                className="text-[#5F4B3C]/5"
                strokeWidth="3"
                stroke="currentColor"
                fill="none"
                d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
              />
              <path
                className="text-[#C5A880] transition-all duration-1000"
                strokeDasharray={`${progressPercent}, 100`}
                strokeWidth="3"
                strokeLinecap="round"
                stroke="currentColor"
                fill="none"
                d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
              />
            </svg>
            <div className="absolute inset-0 flex items-center justify-center text-[11px] font-bold text-[#3E3027] font-mono">
              {progressPercent}%
            </div>
          </div>
        </div>

        {/* Ledger & API Cost Card */}
        <div className="p-6 rounded-3xl border border-[#5F4B3C]/8 bg-[#FDFBF7] shadow-sm flex items-center justify-between gap-6">
          <div className="space-y-1 text-left">
            <span className="text-[10px] font-bold uppercase tracking-widest text-[#8D735E]">Ledger Spend</span>
            <h4 className="font-serif text-xl font-bold text-[#3E3027] flex items-center gap-0.5">
              <IndianRupee className="w-4 h-4 text-[#C5A880]" />
              {totalCost.toFixed(2)}
            </h4>
            <p className="text-[10px] text-[#8D735E] font-semibold leading-relaxed">
              API allocation: ₹100.00 max
            </p>
          </div>
          <div className="w-12 h-12 rounded-2xl bg-[#FAF8F5] border border-[#5F4B3C]/8 flex items-center justify-center text-lg shadow-inner">
            💳
          </div>
        </div>

        {/* Campaign Health Status */}
        <div className="p-6 rounded-3xl border border-[#5F4B3C]/8 bg-[#FDFBF7] shadow-sm flex items-center justify-between gap-6">
          <div className="space-y-1 text-left">
            <span className="text-[10px] font-bold uppercase tracking-widest text-[#8D735E]">System Health</span>
            <h4 className="font-serif text-xl font-bold text-[#3E3027]">
              {isPipelineComplete ? "Excellent" : state.strategy ? "Rendering" : "Idle Ready"}
            </h4>
            <p className="text-[10px] text-[#8D735E] font-semibold leading-relaxed">
              Compliance checks: {isPipelineComplete ? "Passed" : "Awaiting files"}
            </p>
          </div>
          <div className="w-12 h-12 rounded-2xl bg-[#FAF8F5] border border-[#5F4B3C]/8 flex items-center justify-center text-lg shadow-inner">
            🌿
          </div>
        </div>

      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Brand identity overview details */}
        <div className="lg:col-span-2 space-y-8">
          <div className="p-6 rounded-3xl border border-[#5F4B3C]/8 bg-[#FDFBF7] space-y-6 shadow-sm">
            <h3 className="font-serif font-bold text-base text-[#3E3027]">Current Brand Guidelines</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-8 text-xs leading-relaxed">
              <div className="space-y-1.5 border-l-2 border-[#C5A880]/30 pl-4 py-0.5">
                <span className="font-bold text-[#C5A880] uppercase tracking-wider text-[9px] block">Target Audience Profile</span>
                <p className="text-[#8D735E] font-medium">{state.strategy?.target_audience || "Launch campaign first to build segments."}</p>
              </div>
              <div className="space-y-1.5 border-l-2 border-[#C5A880]/30 pl-4 py-0.5">
                <span className="font-bold text-[#C5A880] uppercase tracking-wider text-[9px] block">Campaign Tone Suffix</span>
                <p className="text-[#8D735E] font-medium">{state.strategy?.tone || "Warm, inviting, and premium."}</p>
              </div>
            </div>
          </div>

          {/* Previous Campaigns History list */}
          <div className="space-y-4">
            <div className="flex items-center gap-2 border-b border-[#5F4B3C]/8 pb-2">
              <Archive className="w-4.5 h-4.5 text-[#C5A880]" />
              <h3 className="font-serif font-bold text-base text-[#3E3027]">Archived Campaign Records</h3>
            </div>
            
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {archivedCampaigns.map((camp) => (
                <div 
                  key={camp.id}
                  onClick={() => setSelectedArchive(camp)}
                  className="p-5 rounded-2xl border border-[#5F4B3C]/8 bg-[#FDFBF7] text-left space-y-3 cursor-pointer hover:border-[#C5A880]/30 hover:scale-[1.01] active:scale-99 transition-all duration-300 shadow-sm relative group"
                >
                  <span className="text-[8px] font-bold tracking-widest text-[#B89047] uppercase block">{camp.date}</span>
                  <h4 className="font-serif font-bold text-xs text-[#3E3027] line-clamp-1 group-hover:text-[#C5A880] transition-colors">{camp.name}</h4>
                  <div className="flex justify-between items-center text-[9px] text-[#8D735E] font-mono border-t border-[#5F4B3C]/5 pt-2">
                    <span>{camp.reach.split(" ")[0]} clicks</span>
                    <span className="font-bold">{camp.cost}</span>
                  </div>
                </div>
              ))}
              {archivedCampaigns.length === 0 && (
                <p className="text-xs text-[#8D735E] italic py-6 col-span-3 text-center">No archived campaign records found in this browser.</p>
              )}
            </div>
          </div>
        </div>

        {/* Timeline activity summary */}
        <div className="space-y-6">
          <div className="p-6 rounded-3xl border border-[#5F4B3C]/8 bg-[#FDFBF7] space-y-4 shadow-sm">
            <h3 className="font-serif font-bold text-base text-[#3E3027] flex items-center gap-2">
              <Activity className="w-4 h-4 text-[#C5A880]" />
              <span>Pipeline Logs</span>
            </h3>
            
            <div className="space-y-4">
              {state.execution_logs.slice(-3).reverse().map((log, i) => (
                <div key={i} className="flex gap-3 items-start text-xs pl-0.5 py-0.5">
                  <div className={`w-2 h-2 rounded-full mt-1.5 shrink-0 ${log.status === "success" ? "bg-[#5C6F59] shadow-[0_0_6px_#5C6F59]" : "bg-rose-500 shadow-[0_0_6px_#EF4444]"}`} />
                  <div className="space-y-0.5">
                    <span className="font-bold text-[#3E3027]">{log.agent}</span>
                    <span className="text-[#8D735E] block leading-relaxed font-medium">{log.message}</span>
                  </div>
                </div>
              ))}
              {state.execution_logs.length === 0 && (
                <p className="text-xs text-[#8D735E] italic">No agent log files synced yet.</p>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Interactive Overlay modal for historical campaign detail */}
      <AnimatePresence>
        {selectedArchive && (
          <div className="fixed inset-0 bg-[#3E3027]/25 backdrop-blur-sm flex items-center justify-center p-4 z-50">
            <motion.div 
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }}
              className="bg-[#FDFBF7] border border-[#5F4B3C]/10 rounded-3xl p-6 max-w-lg w-full space-y-6 shadow-xl relative text-left"
            >
              <button 
                onClick={() => setSelectedArchive(null)}
                className="absolute top-4 right-4 p-1.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] text-[#8D735E] hover:text-[#3E3027] transition-all"
              >
                <X className="w-4 h-4" />
              </button>

              <div className="space-y-1">
                <span className="text-[9px] font-bold uppercase tracking-widest text-[#B89047] font-mono">{selectedArchive.date}</span>
                <h3 className="font-serif text-xl font-bold text-[#3E3027]">{selectedArchive.name}</h3>
              </div>

              <div className="space-y-4 text-xs leading-relaxed font-medium text-[#8D735E]">
                <div className="space-y-0.5">
                  <span className="text-[9px] font-bold uppercase tracking-wider text-[#3E3027] block">Campaign Goal</span>
                  <p className="text-[#8D735E]">{selectedArchive.goal}</p>
                </div>
                <div className="space-y-0.5">
                  <span className="text-[9px] font-bold uppercase tracking-wider text-[#3E3027] block">Brand Voice Tone</span>
                  <p className="text-[#8D735E] capitalize">{selectedArchive.tone}</p>
                </div>
                <div className="space-y-1">
                  <span className="text-[9px] font-bold uppercase tracking-wider text-[#3E3027] block">Content Pillars Utilized</span>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {selectedArchive.pillars.map((pil, idx) => (
                      <span key={idx} className="bg-[#FAF8F5] border border-[#5F4B3C]/8 text-[#3E3027] px-2.5 py-0.5 rounded-full text-[10px] font-semibold">
                        {pil}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex justify-between items-center border-t border-[#5F4B3C]/10 pt-4 text-xs font-semibold">
                <div className="space-y-0.5">
                  <span className="text-[9px] font-bold text-[#8D735E] uppercase tracking-wider block">Performance</span>
                  <span className="text-[#3E3027] font-bold">{selectedArchive.reach}</span>
                </div>
                <div className="space-y-0.5 text-right">
                  <span className="text-[9px] font-bold text-[#8D735E] uppercase tracking-wider block">Ledger Cost</span>
                  <span className="text-[#B89047] font-bold font-mono">{selectedArchive.cost}</span>
                </div>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

    </div>
  );
};

/* ==========================================
   2. CAMPAIGN STUDIO (Generate campaign view with steps)
   ========================================== */
export const GenerateCampaignView: React.FC<{
  state: AgentState;
  status: "idle" | "running";
  onTrigger: (prompt: string, name: string) => void;
  onNavigate: (tab: string) => void;
  onReset: () => void;
}> = ({ state, status, onTrigger, onNavigate, onReset }) => {
  const [prompt, setPrompt] = useState<string>("");
  const [campaignName, setCampaignName] = useState<string>("");
  
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) return;
    onTrigger(prompt, campaignName.trim() || "Untitled Campaign");
  };

  const EXAMPLES = [
    {
      label: "Hazelnut Cold Brew Promo",
      text: "Launch our new Hazelnut Cold Brew with a 20% discount. Target college students and young professionals. Increase café visits and Instagram engagement. Highlight our cozy ambience and premium coffee."
    },
    {
      label: "Peach Iced Tea Summer Deal",
      text: "Promote our fresh house-brewed Peach Iced Tea for the summer heat. Offer a buy-one-get-one-free deal on weekdays. Target office workers and remote freelancers. Focus on refreshingly cool flavors and comfy seating."
    },
    {
      label: "Study Table Campaign",
      text: "Highlight our work-friendly ambience with free high-speed Wi-Fi. Target students and digital nomads. Offer a special study-table discount of 15% on afternoon orders. Focus on productivity and great coffee."
    }
  ];

  return (
    <div className="max-w-3xl space-y-8 animate-fade-in pb-16 text-left">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[#5F4B3C]/8 pb-4">
        <div>
          <h2 className="font-serif text-3xl font-bold tracking-tight text-[#3E3027]">AI Campaign Brief</h2>
          <p className="text-xs text-[#8D735E] mt-1">
            Describe your marketing goals for Brew & Bloom Café in plain English. The AI will formulate your campaign automatically.
          </p>
        </div>
        
        {(state.strategy || state.posts) && status === "idle" && (
          <button 
            onClick={onReset}
            className="self-start sm:self-auto px-4 py-2 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-xs font-bold text-rose-600 transition-all flex items-center gap-1.5 shrink-0"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Wipe Session
          </button>
        )}
      </div>

      <AnimatePresence mode="wait">
        {status === "running" ? (
          <motion.div 
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            className="p-10 rounded-3xl border border-[#5F4B3C]/10 bg-[#FDFBF7] text-center space-y-6 shadow-sm"
          >
            <div className="flex justify-center">
              <div className="w-14 h-14 rounded-full border border-[#C5A880]/30 border-t-[#3E3027] animate-spin" />
            </div>
            <div className="space-y-2">
              <h3 className="font-serif font-bold text-lg text-[#3E3027]">Analyzing Brief & Launching agents...</h3>
              <p className="text-xs text-[#8D735E] max-w-md mx-auto leading-relaxed font-medium">
                Parsing campaign parameters, conducting trend research, and generating strategy pillars. This will complete in 15-30 seconds.
              </p>
            </div>
            
            {state.current_agent && state.current_agent !== "None" && (
              <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#FAF8F5] border border-[#5F4B3C]/8 text-xs font-bold text-[#3E3027]">
                <span className="w-1.5 h-1.5 rounded-full bg-[#5C6F59] animate-pulse" />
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
            <div className="p-6 rounded-3xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-5 shadow-sm text-left">
              <div className="flex items-center justify-between border-b border-[#5F4B3C]/10 pb-3">
                <div>
                  <h3 className="font-serif font-bold text-lg text-[#3E3027]">
                    {campaignName || "Active Campaign"}
                  </h3>
                  <p className="text-[10px] text-[#8D735E] font-semibold mt-0.5">Campaign Parameters Decided</p>
                </div>
                <span className="text-[9px] font-bold uppercase tracking-wider text-[#5C6F59] bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full">
                  Decided Specs
                </span>
              </div>
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs leading-relaxed">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-[#3E3027] font-bold">
                    <Coffee className="w-4 h-4 text-[#C5A880]" />
                    <span>Café Name & Brand</span>
                  </div>
                  <p className="text-[#8D735E] font-medium pl-6">{state.business_details.name || "Brew & Bloom Café"}</p>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center gap-2 text-[#3E3027] font-bold">
                    <MapPin className="w-4 h-4 text-[#C5A880]" />
                    <span>Location specs</span>
                  </div>
                  <p className="text-[#8D735E] font-medium pl-6">{state.business_details.location}</p>
                </div>

                <div className="space-y-1 md:col-span-2 border-t border-[#5F4B3C]/5 pt-3">
                  <div className="flex items-center gap-2 text-[#3E3027] font-bold">
                    <Target className="w-4 h-4 text-[#C5A880]" />
                    <span>Campaign Details & Extraction Goal</span>
                  </div>
                  <p className="text-[#8D735E] font-medium pl-6 whitespace-pre-wrap">{state.business_details.goal}</p>
                </div>

                <div className="space-y-1 md:col-span-2 border-t border-[#5F4B3C]/5 pt-3">
                  <div className="flex items-center gap-2 text-[#3E3027] font-bold">
                    <Sparkles className="w-4 h-4 text-[#C5A880]" />
                    <span>Static Value Proposition (USP)</span>
                  </div>
                  <p className="text-[#8D735E] font-medium pl-6 italic">"{state.business_details.usp}"</p>
                </div>

                <div className="space-y-1 border-t border-[#5F4B3C]/5 pt-3">
                  <div className="flex items-center gap-2 text-[#3E3027] font-bold">
                    <Smile className="w-4 h-4 text-[#C5A880]" />
                    <span>Brand Tone</span>
                  </div>
                  <p className="text-[#8D735E] font-medium pl-6 capitalize">{state.business_details.tone}</p>
                </div>
              </div>

              <div className="pt-4 border-t border-[#5F4B3C]/10 flex gap-3">
                <button 
                  onClick={() => onNavigate("strategy")}
                  className="px-5 py-3 rounded-xl bg-[#3E3027] text-[#FAF8F5] hover:bg-[#5F4B3C] text-xs font-bold transition-all shadow-md shadow-[#3E3027]/10"
                >
                  Review Strategy Blueprint
                </button>
                <button 
                  onClick={onReset}
                  className="px-5 py-3 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-xs font-bold text-rose-600 transition-all"
                >
                  Reset Session & Start New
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
            <div className="p-8 rounded-3xl border border-[#5F4B3C]/10 bg-white space-y-6 shadow-sm relative">
            {/* Campaign Name */}
              <div className="space-y-2">
                <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Campaign Name</label>
                <input
                  type="text"
                  value={campaignName}
                  onChange={(e) => setCampaignName(e.target.value)}
                  placeholder="e.g. Monsoon Menu Launch, Cold Brew Summer Promo…"
                  className="w-full px-5 py-3.5 rounded-2xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-sm text-[#3E3027] font-semibold placeholder:text-[#8D735E]/40"
                />
              </div>

              <div className="space-y-2">
                <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Campaign Brief</label>
                <textarea 
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  placeholder="Describe the campaign parameters (products, discounts, goals, target demographics)..."
                  rows={5}
                  className="w-full px-5 py-4 rounded-2xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-sm text-[#3E3027] leading-relaxed font-semibold placeholder:text-[#8D735E]/50 resize-none shadow-inner animate-fade-in"
                  required
                />
              </div>

              <button 
                type="submit"
                className="w-full py-4 rounded-2xl bg-[#3E3027] text-[#FAF8F5] hover:bg-[#5F4B3C] text-xs font-bold transition-all flex items-center justify-center gap-2 shadow-md shadow-[#3E3027]/10 animate-fade-in"
              >
                <Play className="w-4 h-4 fill-[#FAF8F5]" />
                Launch AI Campaign
              </button>
            </div>

            {/* Helper Examples */}
            <div className="space-y-3">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E] block">Or Try An Example Prompt:</span>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {EXAMPLES.map((ex, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => { setPrompt(ex.text); setCampaignName(ex.label); }}
                    className="p-5 rounded-2xl border border-[#5F4B3C]/8 bg-[#FDFBF7] text-left space-y-2 hover:border-[#C5A880]/30 hover:scale-[1.01] active:scale-99 transition-all duration-300 shadow-sm"
                  >
                    <h4 className="font-serif font-bold text-xs text-[#3E3027]">{ex.label}</h4>
                    <p className="text-[10px] text-[#8D735E] line-clamp-3 leading-relaxed font-medium">{ex.text}</p>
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
  const [pillarsInput, setPillarsInput] = useState(strategy?.content_pillars.join(", ") || "");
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
      <div className="p-8 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] text-center space-y-4 max-w-md mx-auto my-12 shadow-sm animate-fade-in">
        <AlertTriangle className="w-8 h-8 text-[#C5A880] mx-auto animate-pulse" />
        <h3 className="font-serif font-bold text-lg text-[#3E3027]">No Strategy Formulated</h3>
        <p className="text-xs text-[#8D735E]">
          Run Phase 1 agents first in the Campaign Studio.
        </p>
        <button 
          onClick={() => onNavigate("generate")}
          className="px-4.5 py-2.5 rounded-xl bg-[#3E3027] text-[#FAF8F5] text-xs font-bold transition-all"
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
      content_pillars: pillarsInput.split(",").map(p => p.trim()).filter(Boolean),
    };
    onApprove(updatedStrategy);
  };

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div>
        <h2 className="font-serif text-3xl font-bold tracking-tight text-[#3E3027]">🚦 Human-in-the-Loop Checkpoint</h2>
        <p className="text-xs text-[#8D735E] mt-1">
          Review audited facts, customize content pillars, and trigger assets generation.
        </p>
      </div>

      <AnimatePresence mode="wait">
        {status === "running" ? (
          <motion.div 
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            className="p-8 rounded-3xl border border-[#5F4B3C]/10 bg-[#FDFBF7] text-center space-y-6 shadow-sm max-w-xl mx-auto"
          >
            <div className="flex justify-center">
              <div className="w-14 h-14 rounded-full border border-[#C5A880]/30 border-t-[#3E3027] animate-spin" />
            </div>
            <div className="space-y-2">
              <h3 className="font-serif font-bold text-xl text-[#3E3027]">Generating Media Deliverables...</h3>
              <p className="text-xs text-[#8D735E] leading-relaxed font-medium">
                Drawing creative graphics (FLUX) and compiling vertical MP4 reels (MoviePy). This can take 30-90 seconds.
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
                <div className="p-6 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-4 shadow-sm">
                  <h3 className="font-serif font-bold text-[#3E3027] border-b border-[#FAF8F5] pb-2 text-xs uppercase tracking-wider font-semibold">Audited Trends</h3>
                  <div className="space-y-3 text-xs leading-relaxed">
                    <div>
                      <span className="font-bold text-[#3E3027] block mb-0.5">Scraped Keywords</span>
                      <p className="text-[#8D735E] font-semibold">{research.trends?.join(", ") || "None"}</p>
                    </div>
                    <div>
                      <span className="font-bold text-[#3E3027] block mb-0.5">Vibe Markers</span>
                      <p className="text-[#8D735E] font-semibold">{research.seasonal_vibes?.join(", ") || "None"}</p>
                    </div>
                  </div>
                </div>
              )}

              {audit && (
                <div className="p-6 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-4 shadow-sm">
                  <h3 className="font-serif font-bold text-[#3E3027] border-b border-[#FAF8F5] pb-2 text-xs uppercase tracking-wider font-semibold">Audited Facts</h3>
                  <div className="space-y-4 text-xs leading-relaxed">
                    <ul className="list-disc pl-4 space-y-1.5 text-[#8D735E] font-semibold">
                      {audit.facts?.slice(0, 3).map((f, idx) => <li key={idx}>{f}</li>)}
                    </ul>
                  </div>
                </div>
              )}
            </div>

            {/* Customization values */}
            <form onSubmit={handleApprove} className="lg:col-span-2 p-6 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-6 shadow-sm">
              <div className="flex items-center justify-between border-b border-[#FAF8F5] pb-4">
                <h3 className="font-serif font-bold text-xl text-[#3E3027]">Refine Strategy</h3>
                {state.posts && (
                  <span className="text-[10px] font-bold bg-emerald-50 border border-emerald-250 text-[#5C6F59] px-3 py-1 rounded-full flex items-center gap-1">
                    <CheckCircle className="w-3.5 h-3.5" /> Approved
                  </span>
                )}
              </div>
              
              <div className="space-y-5">
                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Campaign Objective</label>
                  <input 
                    type="text"
                    value={objective}
                    onChange={e => setObjective(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-xs text-[#3E3027] font-semibold disabled:opacity-50"
                    required
                    disabled={!!state.posts}
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Tone & Style</label>
                  <input 
                    type="text"
                    value={tone}
                    onChange={e => setTone(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-xs text-[#3E3027] font-semibold disabled:opacity-50"
                    required
                    disabled={!!state.posts}
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Content Pillars (comma separated)</label>
                  <input 
                    type="text"
                    value={pillarsInput}
                    onChange={e => setPillarsInput(e.target.value)}
                    className="w-full px-4 py-2.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-xs text-[#3E3027] font-semibold disabled:opacity-50"
                    required
                    disabled={!!state.posts}
                  />
                </div>
              </div>

              <div className="pt-2">
                {state.posts ? (
                  <div className="space-y-3">
                    <div className="p-4 rounded-xl border border-emerald-100 bg-emerald-50 text-xs font-bold text-[#5C6F59] flex items-center gap-2.5">
                      <CheckCircle className="w-5 h-5 shrink-0" />
                      <span>Campaign compiled successfully! View media layout.</span>
                    </div>
                    <button 
                      type="button"
                      onClick={() => onNavigate("posts")}
                      className="w-full py-3 rounded-xl bg-[#3E3027] text-[#FAF8F5] hover:bg-[#5F4B3C] text-xs font-bold transition-all"
                    >
                      Browse Deliverables
                    </button>
                  </div>
                ) : (
                  <button 
                    type="submit"
                    className="w-full py-3.5 rounded-xl bg-[#3E3027] text-[#FAF8F5] hover:bg-[#5F4B3C] text-xs font-bold transition-all shadow-md shadow-[#3E3027]/10"
                  >
                    <Check className="w-4 h-4 text-[#FAF8F5]" />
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
  onNavigate: (tab: string) => void;
}> = ({ state, onNavigate }) => {
  const days = state.content_plan?.days || [];
  const posts = state.posts || [];
  const reels = state.reels || [];
  const [sessionBuster] = useState(() => Date.now());

  if (days.length === 0) {
    return (
      <div className="p-8 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] text-center space-y-4 max-w-md mx-auto my-12 shadow-sm animate-fade-in">
        <AlertTriangle className="w-8 h-8 text-[#C5A880] mx-auto animate-pulse" />
        <h3 className="font-serif font-bold text-lg text-[#3E3027]">No Calendar Scheduled</h3>
        <p className="text-xs text-[#8D735E]">
          Content is scheduled in Phase 2. Open Strategy gate first.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div>
        <h2 className="font-serif text-3xl font-bold tracking-tight text-[#3E3027]">Content Calendar</h2>
        <p className="text-xs text-[#8D735E] mt-1">
          Exactly 5 Feed posts and 2 reels structured sequentially across a 7-day layout.
        </p>
      </div>

      <div className="space-y-6 max-w-5xl mx-auto">
        {days.map((day, idx) => {
          const post = day.format === "post" ? posts.find(p => p.day === day.day) : null;
          const reel = day.format === "reel" ? reels.find(r => r.day === day.day) : null;
          
          return (
            <div 
              key={idx} 
              className="p-8 rounded-3xl border border-[#5F4B3C]/10 bg-[#FDFBF7] grid grid-cols-1 md:grid-cols-5 gap-8 shadow-sm hover:border-[#C5A880]/30 transition-all duration-300 relative group overflow-hidden"
            >
              {/* Media Preview (2 Columns for larger display) */}
              <div className="md:col-span-2 flex flex-col justify-center">
                {post ? (
                  <div className="relative aspect-[4/5] rounded-2xl overflow-hidden bg-[#FAF8F5] border border-[#5F4B3C]/10 shadow-md w-full">
                    <img 
                      src={`${getAssetUrl(post.image_file_path)}?t=${sessionBuster}`} 
                      alt={`Day ${day.day} post`}
                      className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-103"
                    />
                  </div>
                ) : reel ? (
                  <div className="relative aspect-[9/16] rounded-2xl overflow-hidden bg-black border border-[#5F4B3C]/10 shadow-md flex items-center justify-center w-full">
                    <video 
                      src={getAssetUrl(reel.video_file_path)} 
                      className="w-full h-full object-cover"
                      preload="metadata"
                      controls
                      playsInline
                    />
                  </div>
                ) : (
                  <div className="aspect-[4/5] rounded-2xl border border-dashed border-[#5F4B3C]/12 bg-[#FAF8F5] flex flex-col items-center justify-center p-6 text-center w-full">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E] animate-pulse">Compiling Visuals...</span>
                  </div>
                )}
              </div>

              {/* Text specifications (3 Columns) */}
              <div className="md:col-span-3 flex flex-col justify-between space-y-5">
                <div className="space-y-4">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-[#3E3027] bg-[#FAF8F5] border border-[#5F4B3C]/10 px-3 py-1 rounded-xl shadow-inner font-mono">
                      DAY {day.day}
                    </span>
                    <span className={`text-[9px] font-bold px-2.5 py-0.5 rounded-full border uppercase tracking-wider font-mono ${
                      day.format === "reel" 
                        ? "bg-amber-50 text-[#B89047] border-[#C5A880]/30" 
                        : "bg-[#FAF8F5] text-[#3E3027] border-[#5F4B3C]/10"
                    }`}>
                      {day.format}
                    </span>
                  </div>

                  <div className="space-y-2">
                    <h3 className="font-serif text-2xl font-bold text-[#3E3027] leading-tight">
                      {day.topic}
                    </h3>
                    <p className="text-xs text-[#8D735E] leading-relaxed font-semibold">
                      {day.content_idea}
                    </p>
                  </div>

                  {/* Dynamic Caption / Script Display */}
                  {post && post.caption && (
                    <div className="p-4.5 rounded-2xl bg-[#3E3027]/5 border border-[#5F4B3C]/5 space-y-2">
                      <span className="text-[9px] font-bold uppercase tracking-widest text-[#8D735E] block">Generated Instagram Caption</span>
                      <p className="text-xs text-[#3E3027] leading-relaxed font-medium">
                        {post.caption}
                      </p>
                      {post.hashtags && post.hashtags.length > 0 && (
                        <p className="text-[10px] text-[#C5A880] font-mono font-bold leading-normal">
                          {post.hashtags.join(" ")}
                        </p>
                      )}
                    </div>
                  )}

                  {reel && reel.script && (
                    <div className="p-4.5 rounded-2xl bg-[#C5A880]/5 border border-[#C5A880]/12 space-y-2">
                      <span className="text-[9px] font-bold uppercase tracking-widest text-[#B89047] block">Generated Reel Script & Plan</span>
                      <p className="text-xs text-[#3E3027] leading-relaxed font-medium whitespace-pre-wrap italic">
                        "{reel.script}"
                      </p>
                      {reel.voiceover_text && (
                        <div className="border-t border-[#C5A880]/15 pt-2 mt-2">
                          <span className="text-[9px] font-bold uppercase tracking-widest text-[#8D735E] block">Voiceover Narration</span>
                          <p className="text-xs text-[#8D735E] leading-relaxed font-medium">
                            {reel.voiceover_text}
                          </p>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="text-xs font-semibold pt-2">
                    <span className="font-bold text-[#3E3027]">CTA Target: </span>
                    <span className="text-[#8D735E] italic">"{day.cta}"</span>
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
}> = ({ state }) => {
  const [filter, setFilter] = useState<"all" | "posts" | "reels">("all");
  const posts = state.posts || [];
  const reels = state.reels || [];
  const [sessionBuster] = useState(() => Date.now());

  if (posts.length === 0 && reels.length === 0) {
    return (
      <div className="p-8 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] text-center space-y-4 max-w-md mx-auto my-12 shadow-sm animate-fade-in">
        <AlertTriangle className="w-8 h-8 text-[#C5A880] mx-auto animate-pulse" />
        <h3 className="font-serif font-bold text-lg text-[#3E3027]">No Media Compiled Yet</h3>
        <p className="text-xs text-[#8D735E]">
          Images and video files are generated during Phase 2. Run Strategy checkpoint first.
        </p>
      </div>
    );
  }

  // Filter list
  const showPosts = filter === "all" || filter === "posts";
  const showReels = filter === "all" || filter === "reels";

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[#5F4B3C]/8 pb-4">
        <div>
          <h2 className="font-serif text-3xl font-bold tracking-tight text-[#3E3027]">Media Gallery</h2>
          <p className="text-xs text-[#8D735E] mt-1">
            Displaying FLUX post templates and vertical MP4 video reels side-by-side.
          </p>
        </div>

        {/* Filter Pill selectors */}
        <div className="flex items-center gap-1.5 p-1 rounded-xl bg-[#3E3027]/5 border border-[#3E3027]/8 text-xs font-bold">
          <button 
            onClick={() => setFilter("all")} 
            className={`px-3 py-1.5 rounded-lg transition-all ${filter === "all" ? "bg-[#3E3027] text-[#FAF8F5]" : "text-[#8D735E] hover:text-[#3E3027]"}`}
          >
            All Items
          </button>
          <button 
            onClick={() => setFilter("posts")} 
            className={`px-3 py-1.5 rounded-lg transition-all ${filter === "posts" ? "bg-[#3E3027] text-[#FAF8F5]" : "text-[#8D735E] hover:text-[#3E3027]"}`}
          >
            Feed Posts
          </button>
          <button 
            onClick={() => setFilter("reels")} 
            className={`px-3 py-1.5 rounded-lg transition-all ${filter === "reels" ? "bg-[#3E3027] text-[#FAF8F5]" : "text-[#8D735E] hover:text-[#3E3027]"}`}
          >
            Video Reels
          </button>
        </div>
      </div>

      {/* Masonry Columns */}
      <div className="columns-1 md:columns-2 gap-6 space-y-6">
        
        {/* Posts */}
        {showPosts && posts.map((post, idx) => {
          const imgUrl = `${getAssetUrl(post.image_file_path)}?t=${sessionBuster}`;
          return (
            <div 
              key={`post-${idx}`}
              className="break-inside-avoid p-5 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-4 shadow-sm hover:border-[#C5A880]/30 transition-all duration-300 mb-6"
            >
              <div className="relative aspect-[4/5] rounded-xl overflow-hidden bg-[#FAF8F5] border border-[#5F4B3C]/10 shadow-inner">
                <img 
                  src={imgUrl} 
                  alt="Post"
                  className="w-full h-full object-cover"
                />
                <span className="absolute top-2 left-2 bg-[#3E3027]/90 text-[#FAF8F5] font-bold text-[8px] px-2.5 py-0.5 rounded-full uppercase tracking-wider font-mono">
                  DAY {post.day} POST
                </span>
              </div>

              <div className="space-y-3">
                <p className="text-xs text-[#3E3027] font-semibold leading-relaxed">
                  {post.caption}
                </p>
                <div className="flex items-center justify-between border-t border-[#5F4B3C]/8 pt-3">
                  <span className="text-[9px] font-bold text-[#8D735E] font-mono leading-none">
                    FLUX GRAPHIC
                  </span>
                  <div className="flex items-center gap-1.5">
                    <CopyButton text={post.caption} />
                  </div>
                </div>
              </div>
            </div>
          );
        })}

        {/* Reels */}
        {showReels && reels.map((reel, idx) => {
          const videoUrl = getAssetUrl(reel.video_file_path);
          return (
            <div 
              key={`reel-${idx}`}
              className="break-inside-avoid p-5 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-4 shadow-sm hover:border-[#C5A880]/30 transition-all duration-300 mb-6"
            >
              <div className="relative aspect-[9/16] rounded-xl overflow-hidden bg-black border border-[#5F4B3C]/10 shadow-inner">
                {/* Autoplay on hover */}
                <video 
                  src={videoUrl}
                  preload="metadata"
                  loop
                  muted
                  controls
                  playsInline
                  className="w-full h-full object-cover"
                />
                <span className="absolute top-2 left-2 bg-[#C5A880] text-[#3E3027] font-bold text-[8px] px-2 py-0.5 rounded-full uppercase tracking-wider font-mono shadow-sm">
                  DAY {reel.day} REEL
                </span>
              </div>

              <div className="space-y-3">
                <p className="text-xs text-[#3E3027] font-semibold leading-relaxed">
                  {reel.voiceover_text}
                </p>
                <div className="flex items-center justify-between border-t border-[#5F4B3C]/8 pt-3">
                  <span className="text-[9px] font-bold text-[#8D735E] font-mono leading-none">
                    MOVIEPY VIDEO
                  </span>
                  <div className="flex items-center gap-1.5">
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
  readme: string;
}> = ({ state, spendLogs, readme }) => {
  const [search, setSearch] = useState<string>("");
  const [zipProgress, setZipProgress] = useState<string | null>(null);
  const totalCost = spendLogs.reduce((acc, curr) => acc + Number(curr.cost || 0), 0);
  const reports = state.review_report;

  // Filter logs based on search string
  const filteredLogs = spendLogs.filter(log => 
    log.agent.toLowerCase().includes(search.toLowerCase()) || 
    log.tool.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div className="border-b border-[#5F4B3C]/8 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="font-serif text-3xl font-bold tracking-tight text-[#3E3027]">Campaign History & Ledger</h2>
          <p className="text-xs text-[#8D735E] mt-1">
            Search previous ledger runs, check transaction spend, and inspect compliance reports.
          </p>
        </div>

        {/* Global Export inside History panel */}
        {reports !== null && (
          <div className="flex gap-2">
            <button 
              onClick={() => exportCampaignStrategy(state)}
              className="inline-flex items-center gap-1.5 px-4.5 py-2.5 rounded-xl border border-[#C5A880]/40 text-[#B89047] hover:bg-[#C5A880]/5 text-xs font-bold transition-all"
            >
              <FileText className="w-4 h-4" />
              <span>Export strategy</span>
            </button>
            <button 
              onClick={() => downloadCampaignZip(state, setZipProgress)}
              disabled={!!zipProgress}
              className="inline-flex items-center gap-1.5 px-4.5 py-2.5 rounded-xl border border-[#5C6F59]/40 text-[#5C6F59] hover:bg-[#5C6F59]/5 text-xs font-bold transition-all disabled:opacity-60 disabled:cursor-wait"
            >
              <Download className="w-4 h-4" />
              <span>{zipProgress ?? "Export Campaign ZIP"}</span>
            </button>
          </div>
        )}
      </div>

      {/* Search Input bar */}
      <div className="relative max-w-md">
        <span className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none">
          <Search className="w-4 h-4 text-[#8D735E]" />
        </span>
        <input 
          type="text" 
          placeholder="Search by agent name or LLM tool..." 
          value={search}
          onChange={e => setSearch(e.target.value)}
          className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FDFBF7] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-xs text-[#3E3027] font-semibold"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Compliance Reports Checklist */}
        <div className="p-6 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-4 shadow-sm">
          <h3 className="font-serif font-bold text-lg text-[#3E3027] border-b border-[#FAF8F5] pb-2">Compliance Checklists</h3>
          
          {reports ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between text-xs font-semibold">
                <span className="font-bold uppercase tracking-wider text-[#8D735E]">Readiness:</span>
                <span className={`font-bold px-3 py-1 rounded-full text-[10px] border ${
                  reports.ready_for_export 
                    ? "bg-emerald-50 text-[#059669] border-[#059669]/30" 
                    : "bg-rose-50 text-[#DC2626] border-rose-200"
                }`}>
                  {reports.ready_for_export ? "Passed Audit" : "Flagged"}
                </span>
              </div>
              
              <div className="space-y-2">
                {reports.checks?.map((check, i) => (
                  <div key={i} className="flex justify-between items-start text-xs p-3 rounded-lg bg-[#FAF8F5] border border-[#5F4B3C]/10">
                    <div className="space-y-0.5">
                      <span className="font-bold text-[#3E3027] block">{check.item}</span>
                      <p className="text-[#8D735E] leading-relaxed font-medium">{check.note}</p>
                    </div>
                    <span className={`font-bold text-[8px] px-1.5 py-0.5 rounded uppercase font-mono border ${
                      check.status === "pass" ? "text-[#5C6F59] bg-emerald-50/50 border-emerald-200" : "text-rose-600 bg-rose-50/50 border-rose-200"
                    }`}>
                      {check.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-[#8D735E] italic">No review checklist generated yet. Execute Phase 2 to compile assets.</p>
          )}
        </div>

        {/* Ledger run history lists */}
        <div className="p-6 rounded-2xl border border-[#5F4B3C]/10 bg-[#FDFBF7] shadow-sm flex flex-col justify-between">
          <div className="space-y-4">
            <h3 className="font-serif font-bold text-lg text-[#3E3027] border-b border-[#FAF8F5] pb-2">Paid API Spend Ledger</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-[#5F4B3C]/10 text-[#8D735E]">
                    <th className="py-2.5 font-bold uppercase tracking-wider text-[10px]">Agent</th>
                    <th className="py-2.5 font-bold uppercase tracking-wider text-[10px]">Tool/API</th>
                    <th className="py-2.5 font-bold uppercase tracking-wider text-[10px] text-right">Cost (₹)</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredLogs.map((log, i) => (
                    <tr key={i} className="border-b border-[#FAF8F5] text-[#8D735E] hover:text-[#3E3027] transition-colors">
                      <td className="py-3 font-semibold text-[#3E3027]">{log.agent}</td>
                      <td className="py-3 font-mono text-[10px]">{log.tool}</td>
                      <td className="py-3 text-right font-semibold font-mono">₹{Number(log.cost).toFixed(2)}</td>
                    </tr>
                  ))}
                  {filteredLogs.length === 0 && (
                    <tr>
                      <td colSpan={3} className="py-6 text-center text-[#8D735E] italic">
                        No transactions match search parameter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
          
          <div className="p-4 rounded-xl bg-[#FAF8F5] border border-[#5F4B3C]/10 flex items-center justify-between mt-4">
            <span className="text-xs font-bold text-[#3E3027]">Total Run Cost:</span>
            <span className="font-serif text-lg font-bold text-[#B89047] flex items-center gap-0.5">
              <IndianRupee className="w-4 h-4" />
              {totalCost.toFixed(2)} / ₹100.00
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
  config: Record<string, any>;
  onSave: (config: Record<string, any>) => void;
}> = ({ config, onSave }) => {
  const [useCache, setUseCache] = useState(config.settings?.use_cache ?? true);
  const [delaySec, setDelaySec] = useState(config.settings?.gemini_delay_sec ?? 3.0);
  const [llmModel, setLlmModel] = useState(config.settings?.llm_model ?? "gemini-2.0-flash");
  const [fallbackModel, setFallbackModel] = useState(config.settings?.llm_fallback_model ?? "gemini-1.5-flash");
  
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
      }
    };
    onSave(updatedConfig);
  };

  return (
    <div className="max-w-2xl space-y-8 animate-fade-in pb-16 text-left">
      <div>
        <h2 className="font-serif text-3xl font-bold tracking-tight text-[#3E3027]">Studio Configuration</h2>
        <p className="text-xs text-[#8D735E] mt-1">
          Adjust LLM models, SQLite cached queries, and anti-throttling delay settings.
        </p>
      </div>

      <form onSubmit={handleSave} className="p-8 rounded-3xl border border-[#5F4B3C]/10 bg-[#FDFBF7] space-y-6 shadow-sm">
        <h3 className="font-serif font-bold text-xl text-[#3E3027] border-b border-[#FAF8F5] pb-3">Pipeline Controls</h3>
        
        <div className="space-y-5">
          <div className="space-y-1.5">
            <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Primary LLM Orchestrator</label>
            <input 
              type="text" 
              value={llmModel}
              onChange={e => setLlmModel(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-xs text-[#3E3027] font-semibold"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Fallback LLM Orchestrator</label>
            <input 
              type="text" 
              value={fallbackModel}
              onChange={e => setFallbackModel(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-xs text-[#3E3027] font-semibold"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-[10px] font-bold uppercase tracking-wider text-[#8D735E]">Stagger Request Delay (seconds)</label>
            <input 
              type="number" 
              step="0.5"
              value={delaySec}
              onChange={e => setDelaySec(Number(e.target.value))}
              className="w-full px-4 py-2.5 rounded-xl border border-[#5F4B3C]/10 bg-[#FAF8F5] focus:outline-none focus:border-[#C5A880] focus:ring-1 focus:ring-[#C5A880]/20 text-xs text-[#3E3027] font-semibold"
              required
            />
            <span className="text-[9px] text-[#8D735E] leading-normal block font-medium">
              Spaces out API requests to prevent triggering free tier RPM limits.
            </span>
          </div>

          <div className="flex items-center gap-3 pt-2">
            <input 
              type="checkbox" 
              id="useCache"
              checked={useCache}
              onChange={e => setUseCache(e.target.checked)}
              className="w-4.5 h-4.5 rounded border-[#5F4B3C]/10 bg-[#FAF8F5] text-[#3E3027] focus:ring-[#C5A880] cursor-pointer"
            />
            <label htmlFor="useCache" className="text-xs font-bold text-[#8D735E] cursor-pointer">
              Enable SQLite Response Cache
            </label>
          </div>
        </div>

        <div className="pt-2">
          <button 
            type="submit"
            className="w-full py-3 rounded-xl bg-[#3E3027] text-[#FAF8F5] hover:bg-[#5F4B3C] text-xs font-bold transition-all"
          >
            Save Configuration Changes
          </button>
        </div>
      </form>
    </div>
  );
};
