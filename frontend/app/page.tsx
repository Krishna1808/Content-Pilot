"use client";
import { AllMedia, JobControls } from "../components/Controls";
import { API_BASE_URL } from "../services/api";
import { CampaignHistory } from "../components/CampaignHistory";
import { BrandKit, storageKey, type Profiles } from "../components/BrandKit";

import { campaignMedia } from "../components/MediaSettings";
import React, { useState, useEffect, useRef } from "react";
import { Workspace, emptyState } from "../components/Workspace";
import {
  retryCampaign,
  reopenCampaign,
  getCampaignState,
  runPhase1,
  approvePhase2,
  selectCampaign,
  selectedCampaign,
} from "../services/api";
import { AgentState, Strategy } from "../services/types";
import { AgentWorkflowGraph } from "../components/AgentWorkflowGraph";
import {
  DashboardView,
  GenerateCampaignView,
  StrategyGateView,
  ContentCalendarView,
  AssetGalleryView,
  SpendHistoryView,
  ArchivedCampaign,
} from "../components/CampaignViews";
export default function WorkspacePage() {
  const [profiles, setProfiles] = useState<Profiles>(() => {
    try {
      const raw = typeof window !== "undefined" && localStorage.getItem(storageKey);
      const parsed = raw && JSON.parse(raw);
      if (Array.isArray(parsed?.items)) return parsed;
    } catch {
      console.warn("Could not read saved brand profiles.");
    }
    return {items: [], selected: ""};
  });
  async function saveProfiles(next: Profiles) {
    const response=await fetch(API_BASE_URL+"/api/brands",{method:"PUT",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...next,revision:profiles.revision??0})});
    if(!response.ok)throw Error("Brand save failed. Refresh to check for changes in another tab.");
    const saved=await response.json();
    setProfiles(saved);
    try {localStorage.setItem(storageKey, JSON.stringify(saved));} catch { /* Server copy is authoritative. */ }
  }
  const brand = profiles.items.find((b) => b.id === profiles.selected);
  const draftKey = brand ? "pilot-brief-" + brand.id : "pilot-brief";
  const [activeTab, setActiveTab] = useState<string>("dashboard");
  const [campaignStatus, setCampaignStatus] = useState<"idle" | "running">(
    "idle",
  );
  const [state, setState] = useState<AgentState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [archivedCampaigns, setArchivedCampaigns] = useState<
    ArchivedCampaign[]
  >([]);

  const [showCompletionNotification, setShowCompletionNotification] =
    useState<boolean>(false);

  // Watch for pipeline completion transition (running -> idle with review_report ready)
  const prevStatusRef = useRef<"idle" | "running">("idle");
  useEffect(() => {
    if (
      prevStatusRef.current === "running" &&
      campaignStatus === "idle" &&
      state?.review_report
    ) {
      setShowCompletionNotification(true);
    }
    prevStatusRef.current = campaignStatus;
  }, [campaignStatus, state]);

  // Sync state helper
  const syncState = React.useCallback(async () => {
    try {
      const id = selectedCampaign();
      const data = await getCampaignState();
      if (document.querySelector("dialog[open]")) return;
      if (id && selectedCampaign()==="" && !data.state.campaign_id) {
        setState(data.state);setCampaignStatus("idle");setActiveTab("history");return;
      }
      if (id !== selectedCampaign() || (data.state.campaign_id ?? "") !== id) return;
      setState(previous => previous?.campaign_id === data.state.campaign_id &&
        (previous?.revision ?? 0) > (data.state.revision ?? 0) ? previous : data.state);
      setCampaignStatus(data.status);

    } catch (err) {
      console.error(err);
      setError(err instanceof Error ? err.message : "Failed to load campaign data.");
    }
  }, []);

  // Initial load
  useEffect(() => {
    const init = async () => {
      setLoading(true);
      try {
        const brandResponse=await fetch(API_BASE_URL+"/api/brands",{cache:"no-store"});
        if(brandResponse.ok){
          const saved=await brandResponse.json();
          if(saved.revision) setProfiles(saved);
          else setProfiles(prev=>({...prev,revision:0}));
        }
        const stateData = await getCampaignState();
        selectCampaign(stateData.state.campaign_id ?? "");
        setState(stateData.state);
        setCampaignStatus(stateData.status);

        const stored = localStorage.getItem("brew_bloom_campaign_history");
        if (stored)
          setArchivedCampaigns(
            JSON.parse(stored).filter(
              (a: ArchivedCampaign) => !/^arch-[123]$/.test(a.id),
            ),
          );
      } catch (err) {
        console.warn("Workspace unavailable", err);
        setError(err instanceof Error ? err.message : "Failed to load dashboard workspace.");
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
  }, [campaignStatus, syncState]);

  const handleRunPhase1 = async (
    prompt: string,
    name: string,
    tone: string,
    audience: string,
  ) => {
    try {
      setError(null);
      setCampaignStatus("running");
      setActiveTab("workflow");
      const created = await runPhase1(
        prompt,
        brand && {
          id: brand.id,
          name: brand.name,
          category: brand.category,
          location: brand.location,
          usp: brand.usp,
          tone: tone || brand.tone,
          audience: audience || brand.audience,
          color: brand.color,
          accent: brand.accent,
          logo: brand.logo || "",
          media: campaignMedia(brand.media),
          typography: brand.typography || "Editorial",
        },
        name,
      );
      selectCampaign(created.campaign_id);
      sessionStorage.removeItem(draftKey);
      await syncState();
    } catch (err) {
      setCampaignStatus("idle");
      setActiveTab("generate");
      setError(err instanceof Error ? err.message : "Failed to initialize Phase 1.");
    }
  };

  const handleApprovePhase2 = async (editedStrategy: Strategy) => {
    try {
      setError(null);
      setCampaignStatus("running");
      setActiveTab("workflow"); // Watch agents compile visuals
      if (!state?.campaign_id) throw new Error("Select a campaign first.");
      await approvePhase2(editedStrategy, state);
      await syncState();
    } catch (err) {
      setCampaignStatus("idle");
      setError(err instanceof Error ? err.message : "Failed to approve strategy & compile assets.");
    }
  };

  async function resumeCampaign() {
    if (!state || campaignStatus === "running") return;
    setError(null);
    setCampaignStatus("running");
    try {
      await retryCampaign(state);
      setActiveTab("workflow");
      await syncState();
    } catch (err) {
      setCampaignStatus("idle");
      setError(err instanceof Error ? err.message : "Unable to resume campaign.");
    }
  }

  async function switchCampaign(id?: string) {
    setLoading(true);
    setError(null);
    try {
      if (!id) selectCampaign("");
      const response = id ? await reopenCampaign(id) : await getCampaignState();
      selectCampaign(response.state.campaign_id ?? "");
      setState(response.state);
      setCampaignStatus(response.status);
      setShowCompletionNotification(false);
      setActiveTab(id ? "dashboard" : "generate");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to switch campaigns.",
      );
    } finally {
      setLoading(false);
    }
  }

  if (loading)
    return (
      <div className="grid h-dvh place-items-center" role="status">
        Opening Content Pilot…
      </div>
    );
  const data = state ?? emptyState;
  return (
    <Workspace
      brandName={brand?.name}
      tab={activeTab}
      go={setActiveTab}
      state={data}
      running={campaignStatus === "running"}
      online={!!state}
    >
      {campaignStatus==="running" && state && <JobControls state={state} refresh={syncState}/>}
      {campaignStatus === "running" && state?.progress && (
        <div role="status" className="notice stage-progress">
          <strong>Step {state.progress.step} of {state.progress.total}</strong>
          <progress aria-label="Completed steps" max={state.progress.total} value={state.progress.step-1}/>
          <span>{state.progress.detail || state.current_agent.replace(/([a-z])([A-Z])/g,"$1 $2")}</span>
          <small>{state.progress.elapsed}s in this step</small>
        </div>
      )}
      {state?.strategy && (
        <p className="notice">
          Active campaign · {state.campaign_name} ·{" "}
          {state.business_details.name} — switching profiles only affects future
          briefs.
        </p>
      )}
      {!state ? (
        <div className="notice">
          Offline · You can prepare a brief. Connect the backend to generate
          content. <button onClick={() => location.reload()}>Reconnect</button>
        </div>
      ) : (
        error && (
          <div role="alert" className="notice">
            {error}
            <button onClick={() => setError(null)}>Dismiss</button>
          </div>
        )
      )}
      {activeTab === "spend" && campaignStatus === "idle" && state?.review_report && !state.resume_stage && (
        <div className="notice">
          If a media file changed after approval, check it again before export.
          <button onClick={resumeCampaign}>Revalidate files</button>
        </div>
      )}
      {campaignStatus === "idle" && state?.resume_stage && (
        <div className="notice" role="alert">
          {state.stage_failure || "Processing was interrupted. Completed stages are saved."}
          <button onClick={resumeCampaign}>Retry {state.resume_stage}</button>
        </div>
      )}
      {campaignStatus === "idle" && !state?.resume_stage && state?.review_report && !state.review_report.ready_for_export && (
        <div role="status" className="notice">
          {state.review_report.status === "failed" ? <>
            Validation failed. ZIP export is blocked.
            <button onClick={() => setActiveTab("spend")}>View checks</button>
            <button onClick={resumeCampaign}>Retry validation</button>
          </> : state.review_report.needs_integrity_check ? <>
            This campaign needs a fresh file check before approval.
            <button onClick={resumeCampaign}>Revalidate files</button>
          </> : <>
            {state.review_report.status === "manual" ? "Manual review required" : "Awaiting approval"}
            {" · "}Days {[...state.review_report.pending_days,...(state.review_report.pending_reels??[])].sort((a,b)=>a-b).join(", ")}
            <button onClick={() => setActiveTab("posts")}>Review media</button>
            {state.review_report.status === "manual" &&
              <button onClick={resumeCampaign}>Retry unresolved reviews</button>}
          </>}
        </div>
      )}
      {state &&
        !state.review_report && !state.resume_stage &&
        [...new Map(state.execution_logs.map(log => [log.agent, log])).values()].some(log => log.status === "failed") && (
          <div className="notice">
            Generation incomplete · Using draft content.
            <button onClick={() => setActiveTab("workflow")}>
              View AI activity
            </button>
          </div>
        )}
      {showCompletionNotification && state?.review_report && (
        <div className="notice">
          Campaign processing finished{" "}
          <button
            onClick={() => {
              setActiveTab("posts");
              setShowCompletionNotification(false);
            }}
          >
            Review media
          </button>
          <button onClick={() => setShowCompletionNotification(false)}>
            Dismiss
          </button>
        </div>
      )}
      <section className="view" key={activeTab}>
        {activeTab === "dashboard" && (
          <DashboardView
            draftKey={draftKey}
            state={data}
            status={campaignStatus}
            onNavigate={setActiveTab}
            archivedCampaigns={archivedCampaigns}
          />
        )}
        {activeTab === "allmedia" && <AllMedia open={switchCampaign}/>}
        {activeTab === "history" && (
          <CampaignHistory
            active={state?.campaign_id}
            online={!!state}
            busy={campaignStatus === "running"}
            select={switchCampaign}
          />
        )}
        {activeTab === "brands" && (
          <BrandKit profiles={profiles} save={saveProfiles} go={setActiveTab} />
        )}
        {activeTab === "generate" && (
          <GenerateCampaignView
            draftKey={draftKey}
            brand={brand}
            state={data}
            status={campaignStatus}
            online={!!state}
            onTrigger={handleRunPhase1}
            onNavigate={setActiveTab}
            onReset={() => switchCampaign()}
          />
        )}
        {activeTab === "strategy" && (
          <StrategyGateView key={data.campaign_id}
            state={data}
            status={campaignStatus}
            onApprove={handleApprovePhase2}
            onNavigate={setActiveTab}
          />
        )}
        {activeTab === "calendar" && (
          <ContentCalendarView key={data.campaign_id} state={data} onChange={next => {
            if (next.campaign_id === selectedCampaign()) setState(next);
          }} />
        )}
        {activeTab === "posts" && <AssetGalleryView key={data.campaign_id} state={data} onChange={next => {
          if (next.campaign_id === selectedCampaign()) setState(next);
        }} />}
        {activeTab === "workflow" && (
          <AgentWorkflowGraph state={data} status={campaignStatus} />
        )}
        {activeTab === "spend" && (
          <SpendHistoryView
            state={data}
            spendLogs={data.spend_log}
          />
        )}
      </section>
    </Workspace>
  );
}
