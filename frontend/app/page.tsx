"use client";

import React, { useState, useEffect, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { 
  LayoutDashboard, 
  Sparkles, 
  ShieldAlert, 
  Calendar as CalendarIcon, 
  Image as ImageIcon, 
  Video as VideoIcon, 
  Cpu, 
  Receipt, 
  AlertCircle,
  Coffee
} from "lucide-react";
import { 
  getCampaignState, 
  runPhase1, 
  approvePhase2, 
  resetCampaign, 
  getSpendLog, 
  getReadme
} from "../services/api";
import { 
  AgentState, 
  BusinessDetails, 
  Strategy, 
  SpendLogEntry 
} from "../services/types";
import { AgentWorkflowGraph } from "../components/AgentWorkflowGraph";
import { 
  DashboardView, 
  GenerateCampaignView, 
  StrategyGateView, 
  ContentCalendarView, 
  AssetGalleryView, 
  ReelGalleryView, 
  SpendHistoryView,
  ArchivedCampaign
} from "../components/CampaignViews";
import { AmbientCoffeeCanvas } from "../components/AmbientCoffeeCanvas";

// Mock Prepopulated Archived Campaigns
const DEFAULT_ARCHIVES: ArchivedCampaign[] = [
  {
    id: "arch-1",
    name: "Summer Cold Brew Carnival",
    date: "May 2026",
    goal: "Boost iced beverage volume, launch key lime pie parfaits, capture aesthetic sunshine reels.",
    tone: "Sun-drenched, vibrant, laid-back, specialty-focused",
    reach: "12,450 projected clicks",
    cost: "₹34.80",
    pillars: ["Specialty Iced Brewing", "Craft Baking Process", "Garden Patio Seating Layouts"]
  },
  {
    id: "arch-2",
    name: "Artisan Sourdough Launch Week",
    date: "March 2026",
    goal: "Generate morning walk-ins, increase bakery sales by 25%, build local sourdough newsletter signups.",
    tone: "Rustic, authentic, warm, community-centric",
    reach: "9,600 projected clicks",
    cost: "₹28.40",
    pillars: ["Fermentation Science", "Baker's Secret Recipes", "Weekend Morning Rituals"]
  },
  {
    id: "arch-3",
    name: "Cozy Workspace Winter Campaign",
    date: "December 2025",
    goal: "Increase weekday afternoon footfall, promote hot latte bundles, highlight high-speed Wi-Fi zones.",
    tone: "Comforting, warm, academic, productive",
    reach: "11,800 projected clicks",
    cost: "₹41.20",
    pillars: ["Comfort Hot Bakes", "Café Working Rituals", "Lofi Soundscapes & Lighting"]
  }
];

export default function WorkspacePage() {
  const [activeTab, setActiveTab] = useState<string>("dashboard");
  const [campaignStatus, setCampaignStatus] = useState<"idle" | "running">("idle");
  const [state, setState] = useState<AgentState | null>(null);
  const [spendLogs, setSpendLogs] = useState<SpendLogEntry[]>([]);
  const [readme, setReadme] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [archivedCampaigns, setArchivedCampaigns] = useState<ArchivedCampaign[]>([]);
  const [campaignName, setCampaignName] = useState<string>("");
  const [showCompletionNotification, setShowCompletionNotification] = useState<boolean>(false);

  // Watch for pipeline completion transition (running -> idle with review_report ready)
  const prevStatusRef = useRef<"idle" | "running">("idle");
  useEffect(() => {
    if (prevStatusRef.current === "running" && campaignStatus === "idle" && state?.review_report) {
      setShowCompletionNotification(true);
    }
    prevStatusRef.current = campaignStatus;
  }, [campaignStatus, state]);

  // Sync state helper
  const syncState = async () => {
    try {
      const data = await getCampaignState();
      setState(data.state);
      setCampaignStatus(data.status);
      
      if (data.state.posts && spendLogs.length === 0) {
        const [logsData, readmeData] = await Promise.all([
          getSpendLog(),
          getReadme()
        ]);
        setSpendLogs(logsData);
        setReadme(readmeData);
      }
    } catch (err: any) {
      console.error(err);
      setError(err.message || "Failed to load campaign data.");
    }
  };

  // Initial load
  useEffect(() => {
    const init = async () => {
      setLoading(true);
      try {
        const stateData = await getCampaignState();
        setState(stateData.state);
        setCampaignStatus(stateData.status);
        
        const [logsData, readmeData] = await Promise.all([
          getSpendLog().catch(() => []),
          getReadme().catch(() => "")
        ]);
        setSpendLogs(logsData);
        setReadme(readmeData);

        // Load Archived Campaigns from LocalStorage
        const localData = localStorage.getItem("brew_bloom_campaign_history");
        if (localData) {
          setArchivedCampaigns(JSON.parse(localData));
        } else {
          setArchivedCampaigns(DEFAULT_ARCHIVES);
          localStorage.setItem("brew_bloom_campaign_history", JSON.stringify(DEFAULT_ARCHIVES));
        }
      } catch (err: any) {
        console.error(err);
        setError(err.message || "Failed to load dashboard workspace.");
      } finally {
        setLoading(false);
      }
    };
    init();
  }, []);

  // Poll state when running
  useEffect(() => {
    let intervalId: NodeJS.Timeout;
    
    if (campaignStatus === "running") {
      intervalId = setInterval(syncState, 2000);
    } else {
      intervalId = setInterval(syncState, 10000);
    }
    
    return () => {
      if (intervalId) clearInterval(intervalId);
    };
  }, [campaignStatus, spendLogs]);

  const handleRunPhase1 = async (prompt: string, name: string) => {
    try {
      setError(null);
      setCampaignName(name); // store for archive use
      setCampaignStatus("running");
      setActiveTab("workflow");
      await runPhase1(prompt);
      await syncState();
    } catch (err: any) {
      setCampaignStatus("idle");
      setError(err.message || "Failed to initialize Phase 1.");
    }
  };

  const handleApprovePhase2 = async (editedStrategy: Strategy) => {
    try {
      setError(null);
      setCampaignStatus("running");
      setActiveTab("workflow"); // Watch agents compile visuals
      await approvePhase2(editedStrategy);
      await syncState();
    } catch (err: any) {
      setCampaignStatus("idle");
      setError(err.message || "Failed to approve strategy & compile assets.");
    }
  };

  const handleReset = async () => {
    if (window.confirm("Are you sure you want to completely wipe all generated campaign assets, database cache, and start fresh?")) {
      // Archive current campaign dynamically in local storage before reset
      if (state && state.strategy) {
        const campaignCost = state.spend_log.reduce((acc, curr) => acc + Number(curr.cost || 0), 0);
        const newArchive: ArchivedCampaign = {
          id: `arch-${Date.now()}`,
          name: campaignName || state.business_details.name || "Custom Campaign",
          date: new Date().toLocaleDateString("en-US", { month: "long", year: "numeric" }),
          goal: state.business_details.goal || "Brand parameters compilation",
          tone: state.strategy.tone || "Warm & Inviting",
          reach: state.posts ? `${state.posts.length * 1200} projected clicks` : "0 projected clicks",
          cost: `₹${campaignCost.toFixed(2)}`,
          pillars: state.strategy.content_pillars || []
        };
        const updatedArchives = [newArchive, ...archivedCampaigns];
        setArchivedCampaigns(updatedArchives);
        localStorage.setItem("brew_bloom_campaign_history", JSON.stringify(updatedArchives));
      }

      setLoading(true);
      try {
        setError(null);
        await resetCampaign();
        const stateData = await getCampaignState();
        setState(stateData.state);
        setCampaignStatus(stateData.status);
        setSpendLogs([]);
        setReadme("");
        setActiveTab("dashboard");
      } catch (err: any) {
        setError(err.message || "Failed to reset session.");
      } finally {
        setLoading(false);
      }
    }
  };

  // Cinematic Loading State
  if (loading) {
    return (
      <div className="h-screen w-screen flex flex-col items-center justify-center bg-[#FAF8F5] relative overflow-hidden">
        <AmbientCoffeeCanvas />
        <motion.div 
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
          className="relative z-10 flex flex-col items-center space-y-6"
        >
          <div className="relative">
            <div className="w-16 h-16 rounded-full border border-[#C5A880]/30 border-t-[#3E3027] animate-spin" />
            <div className="absolute inset-2 w-12 h-12 rounded-full border border-double border-[#C5A880]/50 flex items-center justify-center text-xl bg-[#FAF8F5]">
              ☕
            </div>
          </div>
          <div className="text-center space-y-1">
            <h2 className="font-serif font-bold text-lg tracking-wide text-[#3E3027]">Brew & Bloom</h2>
            <p className="text-[9px] font-bold tracking-widest uppercase text-[#8D735E] animate-pulse">Brewing AI Marketing Studio</p>
          </div>
        </motion.div>
      </div>
    );
  }

  const cafeName = state?.business_details?.name || "Brew & Bloom Café";

  return (
    <div className="h-screen flex overflow-hidden bg-[#FAF8F5] relative select-none">
      {/* Three.js Canvas Background */}
      <AmbientCoffeeCanvas />
      
      {/* 1. Sidebar Navigation */}
      <aside className="w-68 border-r border-[#5F4B3C]/8 bg-[#FDFBF7]/85 backdrop-blur-md flex flex-col justify-between shrink-0 z-10 relative">
        <div className="space-y-8 py-8">
          {/* Café Dynamic Branding */}
          <div className="px-6 space-y-2">
            <div className="flex items-center gap-3">
              <span className="text-2xl drop-shadow-sm select-none">☕</span>
              <div className="flex flex-col">
                <span className="font-serif font-bold text-lg tracking-tight text-[#3E3027] leading-tight">
                  Brew & Bloom
                </span>
                <span className="text-[9px] font-bold tracking-widest uppercase text-[#C5A880] -mt-0.5 font-sans">
                  Marketing Studio
                </span>
              </div>
            </div>
          </div>

          {/* Navigation links */}
          <nav className="px-3 space-y-1">
            {[
              { id: "dashboard", label: "Dashboard Hub", icon: LayoutDashboard },
              { id: "generate", label: "Campaign Studio", icon: Sparkles },
              { id: "strategy", label: "Strategy Workspace", icon: ShieldAlert, alert: state?.strategy && !state?.posts },
              { id: "calendar", label: "Content Calendar", icon: CalendarIcon },
              { id: "posts", label: "Media Gallery", icon: ImageIcon },
              { id: "workflow", label: "AI Workspace", icon: Cpu, pulse: campaignStatus === "running" },
              { id: "spend", label: "Campaign History", icon: Receipt },
            ].map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button 
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`w-full flex items-center justify-between px-4.5 py-3 rounded-xl text-xs font-bold transition-all duration-300 relative group ${
                    isActive 
                      ? "bg-[#3E3027] text-[#FAF8F5] shadow-md shadow-[#3E3027]/12 translate-x-1" 
                      : "text-[#8D735E] hover:text-[#3E3027] hover:bg-[#3E3027]/5"
                  }`}
                >
                  <div className="flex items-center gap-3.5">
                    <Icon className={`w-4.5 h-4.5 transition-transform duration-300 group-hover:scale-105 ${isActive ? "text-[#C5A880]" : "text-[#8D735E]"}`} />
                    <span className="tracking-wide">{tab.label}</span>
                  </div>
                  
                  {tab.alert && (
                    <span className="w-1.5 h-1.5 rounded-full bg-[#C5A880] shadow-[0_0_6px_#C5A880] animate-pulse" />
                  )}
                  {tab.pulse && (
                    <span className="w-1.5 h-1.5 rounded-full bg-[#5C6F59] animate-ping" />
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Powered by AI badge */}
        <div className="p-5 border-t border-[#5F4B3C]/8 bg-[#FAF8F5]/40">
          <div className="flex items-center gap-2.5 text-[9px] text-[#8D735E] font-bold justify-center uppercase tracking-widest font-sans">
            <span className="w-1.5 h-1.5 rounded-full bg-[#5C6F59] animate-pulse" />
            <span>Agentic Orchestrator Online</span>
          </div>
        </div>
      </aside>

      {/* 2. Main content container */}
      <main className="flex-1 flex flex-col overflow-hidden z-10 relative">


        {/* Global Error Banner */}
        {error && (
          <div className="bg-[#FEF2F2]/90 backdrop-blur-md border-b border-rose-200 px-6 py-3.5 flex items-center justify-between text-xs text-[#DC2626] animate-slide-up">
            <span className="font-bold">Error: {error}</span>
            <button onClick={() => setError(null)} className="font-bold underline hover:text-[#2C221C] transition-colors">
              Dismiss
            </button>
          </div>
        )}

        {/* Deliverables Ready Celebration Banner */}
        <AnimatePresence>
          {showCompletionNotification && (
            <motion.div 
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="bg-[#5C6F59] text-[#FAF8F5] border-b border-[#FAF8F5]/10 overflow-hidden shadow-md flex items-center justify-between px-6 py-4.5 z-20 animate-fade-in"
            >
              <div className="flex items-center gap-3.5">
                <span className="text-2xl select-none">🎉</span>
                <div className="text-left space-y-0.5">
                  <h4 className="font-serif font-bold text-sm tracking-wide text-white">Campaign Compilation Complete!</h4>
                  <p className="text-[10px] text-[#FAF8F5]/80 font-semibold leading-relaxed">
                    All deliverables — including weekly strategy pillars, a 7-day scheduled calendar, 5 post templates, and 2 video reels — are now ready.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-3.5 select-none shrink-0">
                <button 
                  onClick={() => { setShowCompletionNotification(false); setActiveTab("posts"); }}
                  className="px-4 py-1.5 rounded-xl bg-white text-[#5C6F59] text-[10px] font-bold hover:bg-white/90 active:scale-97 transition-all shadow-sm"
                >
                  View Deliverables
                </button>
                <button 
                  onClick={() => setShowCompletionNotification(false)}
                  className="text-xs text-[#FAF8F5]/80 hover:text-white font-bold transition-colors"
                >
                  Dismiss
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Workspace scrollable pane */}
        <div className="flex-1 overflow-y-auto p-8 max-w-[1280px] w-full mx-auto">
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
              className="h-full"
            >
              {state ? (
                <>
                  {activeTab === "dashboard" && (
                    <DashboardView 
                      state={state} 
                      status={campaignStatus} 
                      onNavigate={setActiveTab} 
                      archivedCampaigns={archivedCampaigns}
                    />
                  )}
                  {activeTab === "generate" && (
                    <GenerateCampaignView 
                      state={state} 
                      status={campaignStatus} 
                      onTrigger={handleRunPhase1} 
                      onNavigate={setActiveTab} 
                      onReset={handleReset}
                    />
                  )}
                  {activeTab === "strategy" && (
                    <StrategyGateView 
                      state={state} 
                      status={campaignStatus} 
                      onApprove={handleApprovePhase2} 
                      onNavigate={setActiveTab} 
                    />
                  )}
                  {activeTab === "calendar" && (
                    <ContentCalendarView 
                      state={state} 
                      onNavigate={setActiveTab} 
                    />
                  )}
                  {activeTab === "posts" && (
                    <AssetGalleryView 
                      state={state} 
                    />
                  )}
                  {activeTab === "workflow" && (
                    <AgentWorkflowGraph 
                      state={state} 
                      status={campaignStatus} 
                    />
                  )}
                  {activeTab === "spend" && (
                    <SpendHistoryView 
                      state={state} 
                      spendLogs={spendLogs} 
                      readme={readme} 
                    />
                  )}
                </>
              ) : (
                <div className="text-center py-24 text-[#8D735E] animate-pulse">
                  Syncing state data from Content Pilot backend...
                </div>
              )}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
}
