"use client";

import React, { useState } from "react";
import { motion } from "framer-motion";
import {
  Clock,
  Terminal,
  Activity,
  Layers,
  Search,
  PieChart,
  Compass,
  Calendar,
  Image,
  Video,
  FileCheck,
  ChevronRight,
  Info,
  Edit3,
} from "lucide-react";
import { AgentState } from "../services/types";

interface AgentWorkflowGraphProps {
  state: AgentState;
  status: "idle" | "running";
}

interface WorkflowNode {
  id: string;
  name: string;
  description: string;
  icon: import("lucide-react").LucideIcon;
  matchingAgents: string[];
  duration: string;
  expectedOutput: string;
  promptsSummary: string;
}

const WORKFLOW_NODES: WorkflowNode[] = [
  {
    id: "planner",
    name: "Planner & Orchestrator",
    description:
      "Coordination hub that invokes workflow nodes and updates shared memory.",
    icon: Layers,
    matchingAgents: ["None"],
    duration: "Instant",
    expectedOutput: "Shared state keys initialized & agent router maps built.",
    promptsSummary:
      "State router coordinates next node task execution based on completed keys.",
  },
  {
    id: "research",
    name: "Trend & BI Agent",
    description:
      "Gathers seasonal trends, compiles competitor data, and maps opportunities.",
    icon: Search,
    matchingAgents: ["TrendResearchAgent"],
    duration: "5-10 seconds",
    expectedOutput:
      "List of seasonal hashtags, local KP trends, and competitors audited.",
    promptsSummary:
      "Search Google/HackerNews for Pune specialty café menu interest vectors.",
  },
  {
    id: "analysis",
    name: "Business Analysis Agent",
    description:
      "Audits USP and brand guidelines, validates claims, and checks facts.",
    icon: PieChart,
    matchingAgents: ["BusinessAnalysisAgent"],
    duration: "3-5 seconds",
    expectedOutput:
      "Fact vs Assumption sheets, positioning maps, gaps identified.",
    promptsSummary:
      "Cross-examine cafe specifications sheet with Pune competitor menu files.",
  },
  {
    id: "strategy",
    name: "Strategy Agent",
    description:
      "Formulates target audience, objectives, pillars, and weekly campaign guidelines.",
    icon: Compass,
    matchingAgents: ["StrategyAgent"],
    duration: "4-6 seconds",
    expectedOutput:
      "Campaign objective statement, tone keywords, content pillars.",
    promptsSummary:
      "Synthesize Monsoon campaign guidelines based on validated cafe USP data.",
  },
  {
    id: "content",
    name: "Content Planner Agent",
    description:
      "Schedules the 7-day calendar (exactly 5 static posts and 2 reels).",
    icon: Calendar,
    matchingAgents: ["ContentPlannerAgent"],
    duration: "5-8 seconds",
    expectedOutput:
      "7-day calendar roadmap containing hooks, descriptions, and CTA targets.",
    promptsSummary:
      "Construct weekly sequential schedule (5 static posts + 2 video reels).",
  },
  {
    id: "writer",
    name: "Content Writer Agent",
    description:
      "Generates creative copy, captions, hashtags, and descriptive image/video visual prompts.",
    icon: Edit3,
    matchingAgents: ["ContentWriterAgent"],
    duration: "5-10 seconds",
    expectedOutput:
      "Instagram captions, hashtags, reel scripts, and visual scene plans generated in JSON.",
    promptsSummary:
      "Formulate Instagram marketing copy, hashtags, and image prompts.",
  },
  {
    id: "image",
    name: "Image Agent",
    description:
      "Generates feed images or marks local previews for review.",
    icon: Image,
    matchingAgents: ["ImageAgent"],
    duration: "15-25 seconds",
    expectedOutput:
      "Five feed post images for review.",
    promptsSummary:
      "Synthesize aesthetic visual prompts for café pastries and beverages.",
  },
  {
    id: "video",
    name: "Video Agent",
    description:
      "Drafts scripts, triggers voiceover speech, and compiles MP4 reels via MoviePy.",
    icon: Video,
    matchingAgents: ["VideoAgent"],
    duration: "20-30 seconds",
    expectedOutput:
      "2 vertical vertical video files compiled with gTTS voiceovers.",
    promptsSummary:
      "Draft scene plans, compile subtitles, and layer lofi soundtrack MP3 files.",
  },
  {
    id: "review",
    name: "Review & Packaging Agent",
    description:
      "Fact-audits creatives, runs compliance checks, and generates README summaries.",
    icon: FileCheck,
    matchingAgents: ["ReviewPackagingAgent"],
    duration: "3-5 seconds",
    expectedOutput:
      "Review checklist, unsupported claims flagged, readme output compiled.",
    promptsSummary:
      "Audit compiled asset overlays for compliance with Pune food standard claims.",
  },
];

export const AgentWorkflowGraph: React.FC<AgentWorkflowGraphProps> = ({
  state,
  status,
}) => {
  const [selectedNodeId, setSelectedNodeId] = useState<string>("planner");
  const currentAgent = state.current_agent || "None";
  const logs = state.execution_logs || [];
  const errors = state.errors || [];

  const getNodeStatus = (node: WorkflowNode) => {
    if (status === "running" && node.matchingAgents.includes(currentAgent)) {
      return "running";
    }

    if (node.id === "planner") {
      if (status === "running" && currentAgent === "None") {
        return "running";
      }
      return logs.length > 0 ? "completed" : "waiting";
    }

    const agentErrors = errors.filter((err) =>
      node.matchingAgents.some((ma) => err.includes(ma)),
    );

    const nodeLogs = logs.filter((log) =>
      node.matchingAgents.includes(log.agent),
    );
    const hasFailedLog = nodeLogs.some((l) => l.status === "failed");
    const hasSuccessLog = nodeLogs.some((l) => l.status === "success");

    if (hasFailedLog || agentErrors.length > 0) return "failed";
    if (hasSuccessLog) return "completed";

    return "waiting";
  };

  const selectedNode =
    WORKFLOW_NODES.find((n) => n.id === selectedNodeId) || WORKFLOW_NODES[0];

  return (
    <div className="space-y-8 animate-fade-in pb-16 text-left">
      <div className="flex items-center justify-between border-b border-[var(--muted)]/8 pb-4">
        <div>
          <h2 className="font-sans text-2xl font-bold tracking-tight text-[var(--ink)]">
            AI Team Workspace
          </h2>
          <p className="text-xs text-[var(--muted)]">
            Dynamic visualization of the LangGraph agent pipeline execution
            sequence.
          </p>
        </div>
        <div className="flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[var(--panel)] border border-[var(--muted)]/10 text-xs font-bold text-[var(--muted)] shadow-sm">
          <Activity
            className={`w-3.5 h-3.5 ${status === "running" ? "animate-pulse text-[var(--greenish)]" : "text-[var(--muted)]"}`}
          />
          {status === "running" ? "Agents Orchestrating..." : "Ready / Idle"}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Node pipeline list (7/12 cols) */}
        <div className="lg:col-span-7 space-y-4 relative">
          <div className="absolute left-[31px] top-6 bottom-6 w-0.5 bg-[var(--muted)]/10 -z-10" />

          {WORKFLOW_NODES.map((node, index) => {
            const nodeStatus = getNodeStatus(node);
            const NodeIcon = node.icon;
            const isSelected = selectedNodeId === node.id;

            let cardStyles = "border-[var(--muted)]/8 bg-[var(--panel)]/60";
            let iconContainerStyles =
              "bg-[var(--canvas)] text-[var(--muted)] border-[var(--muted)]/10";
            let badgeText = "Waiting";
            let badgeColor =
              "bg-[var(--canvas)] text-[var(--muted)] border-[var(--muted)]/10";

            if (nodeStatus === "running") {
              cardStyles =
                "border-[var(--accent)] bg-amber-50/20 shadow-[0_4px_24px_rgba(197,168,128,0.12)] ring-1 ring-[var(--accent)]/30";
              iconContainerStyles =
                "bg-amber-50 text-[var(--accent)] border-[var(--accent)]/30";
              badgeText = "Active Now";
              badgeColor =
                "bg-amber-50 text-[var(--accent)] border-[var(--accent)]/30 animate-pulse";
            } else if (nodeStatus === "completed") {
              cardStyles = "border-emerald-100 bg-[var(--greenish)]/5";
              iconContainerStyles =
                "bg-[var(--greenish)]/10 text-[var(--greenish)] border-[var(--greenish)]/20";
              badgeText = "Completed";
              badgeColor =
                "bg-[var(--greenish)]/10 text-[var(--greenish)] border-[var(--greenish)]/20";
            } else if (nodeStatus === "failed") {
              cardStyles = "border-rose-100 bg-rose-50/10";
              iconContainerStyles =
                "bg-rose-50 text-rose-600 border-rose-200/40";
              badgeText = "Error Flagged";
              badgeColor = "bg-rose-50 text-rose-600 border-rose-200/40";
            }

            return (
              <motion.div
                key={node.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.04 }}
                onClick={() => setSelectedNodeId(node.id)}
                className={`flex gap-4 p-4 rounded-xl border transition-all duration-300 relative group overflow-hidden cursor-pointer ${cardStyles} ${
                  isSelected
                    ? "ring-2 ring-[var(--accent)]/40 translate-x-1"
                    : "hover:translate-x-0.5"
                }`}
              >
                <div className="flex flex-col items-center shrink-0">
                  <div
                    className={`w-14 h-14 rounded-xl border flex items-center justify-center transition-all duration-300 ${iconContainerStyles}`}
                  >
                    <NodeIcon className="w-5.5 h-5.5" />
                  </div>
                </div>

                <div className="flex-1 min-w-0 space-y-1 py-0.5">
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="font-semibold text-sm text-[var(--ink)] truncate">
                      {node.name}
                    </h4>
                    <div className="flex items-center gap-2">
                      <span
                        className={`text-[8px] font-bold px-2 py-0.5 rounded-full border uppercase tracking-wider font-mono ${badgeColor}`}
                      >
                        {badgeText}
                      </span>
                      <ChevronRight className="w-3.5 h-3.5 text-[var(--muted)]/60 group-hover:text-[var(--ink)] transition-colors" />
                    </div>
                  </div>
                  <p className="text-xs text-[var(--muted)] leading-relaxed font-medium">
                    {node.description}
                  </p>
                </div>
              </motion.div>
            );
          })}
        </div>

        {/* Inspector panel & terminal logger (5/12 cols) */}
        <div className="lg:col-span-5 space-y-6">
          {/* Node Inspector */}
          <div className="p-6 rounded-3xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-4 shadow-sm">
            <div className="flex items-center gap-2 border-b border-[var(--canvas)] pb-3 text-[var(--ink)]">
              <Info className="w-4.5 h-4.5 text-[var(--accent)]" />
              <h3 className="font-sans font-bold text-sm">
                Agent Inspector Panel
              </h3>
            </div>

            <div className="space-y-4 text-xs leading-relaxed font-medium">
              <div className="space-y-0.5">
                <span className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                  Node Target Name
                </span>
                <p className="text-[var(--ink)] font-semibold">
                  {selectedNode.name}
                </p>
              </div>
              <div className="space-y-0.5">
                <span className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                  Expected Output Key
                </span>
                <p className="text-[var(--muted)]">
                  {selectedNode.expectedOutput}
                </p>
              </div>
              <div className="space-y-0.5">
                <span className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                  Prompt Specifications
                </span>
                <p className="text-[var(--muted)] italic">
                  &ldquo;{selectedNode.promptsSummary}&rdquo;
                </p>
              </div>
              <div className="space-y-0.5">
                <span className="text-xs font-bold uppercase tracking-wider text-[var(--muted)]">
                  Estimated Run Speed
                </span>
                <p className="text-[var(--accent)] font-bold font-mono">
                  {selectedNode.duration}
                </p>
              </div>
            </div>
          </div>

          {/* Trace Logger Console */}
          <div className="p-5 rounded-2xl border border-[var(--muted)]/10 bg-[var(--panel)] space-y-4 shadow-sm">
            <div className="flex items-center gap-2 pb-3 border-b border-[var(--muted)]/10">
              <Terminal className="w-5 h-5 text-[var(--accent)]" />
              <h3 className="font-sans font-bold text-sm text-[var(--ink)]">
                Agent Trace Logs
              </h3>
            </div>

            <div className="h-[280px] overflow-y-auto space-y-3 pr-1 text-xs font-mono leading-relaxed">
              {logs.length === 0 ? (
                <div className="h-full flex flex-col items-center justify-center text-center text-[var(--muted)] py-16 space-y-2">
                  <Clock className="w-6 h-6 text-[var(--accent)]/30 animate-pulse" />
                  <p className="text-xs">No agent logs recorded yet.</p>
                </div>
              ) : (
                logs.map((log, index) => (
                  <div
                    key={index}
                    className={`p-3 rounded-lg border leading-relaxed ${
                      log.status === "failed"
                        ? "bg-rose-50 border-rose-200 text-rose-700"
                        : "bg-[var(--canvas)] border-[var(--muted)]/10 text-[var(--ink)]"
                    }`}
                  >
                    <div className="flex items-center justify-between font-bold mb-1 text-xs uppercase tracking-wider">
                      <span>{log.agent}</span>
                      <span
                        className={
                          log.status === "failed"
                            ? "text-rose-600"
                            : "text-[var(--greenish)]"
                        }
                      >
                        {log.status.toUpperCase()}
                      </span>
                    </div>
                    <div className="text-[var(--muted)] text-xs leading-normal font-sans font-medium">
                      {log.message}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
