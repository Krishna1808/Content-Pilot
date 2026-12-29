import {
  CampaignStateResponse,
  CampaignSummary,
  AgentState,
  Strategy,
  SpendLogEntry,
  ExecutionLogEntry,
} from "./types";

export const API_BASE_URL = process.env.NEXT_PUBLIC_SAME_ORIGIN === "1" ? "" : process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const tabKey = "content-pilot-active-campaign";
export const selectCampaign = (id: string) => sessionStorage.setItem(tabKey, id);
export const selectedCampaign = () => sessionStorage.getItem(tabKey);
function scope() {
  const id = selectedCampaign();
  return id === null ? "" : "?campaign_id=" + encodeURIComponent(id);
}

export const getCampaignState = async (): Promise<CampaignStateResponse> => {
  const res = await fetch(`${API_BASE_URL}/api/campaign/state${scope()}`, {
    cache: "no-store",
  });
  if(res.status===404 && selectedCampaign()){
    selectCampaign("");
    return getCampaignState();
  }
  if (!res.ok) {
    throw new Error(`Failed to fetch state: ${res.statusText}`);
  }
  return res.json();
};

export const runPhase1 = async (
  prompt: string,
  brand?: Record<string, unknown>,
  name?: string,
): Promise<{ status: string; campaign_id: string }> => {
  const res = await fetch(`${API_BASE_URL}/api/campaign/run-phase1`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ prompt, brand, name }),
  });
  if (!res.ok) {
    const err = await res
      .json()
      .catch(() => ({ detail: "Failed to trigger Phase 1" }));
    throw new Error(err.detail || `Failed to trigger Phase 1`);
  }
  return res.json();
};

export const approvePhase2 = async (
  strategy: Strategy,
  state: AgentState,
): Promise<{ status: string }> => {
  const approvalPayload = {
    campaign_id: state.campaign_id,
    revision: state.revision,
    objective: strategy.objective,
    content_pillars: strategy.content_pillars,
    tone: strategy.tone,
  };
  const res = await fetch(`${API_BASE_URL}/api/campaign/approve-phase2`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(approvalPayload),
  });
  if (!res.ok) {
    const err = await res
      .json()
      .catch(() => ({ detail: "Failed to approve strategy" }));
    throw new Error(err.detail || `Failed to approve strategy`);
  }
  return res.json();
};

export async function retryCampaign(state: AgentState) {
  const res = await fetch(API_BASE_URL + "/api/campaign/retry", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({campaign_id: state.campaign_id, revision: state.revision}),
  });
  if (!res.ok) {
    const result = await res.json().catch(() => ({}));
    throw new Error(result.detail || "Could not resume this campaign.");
  }
}

export const resetCampaign = async (): Promise<{ status: string }> => {
  const res = await fetch(`${API_BASE_URL}/api/campaign/reset`, {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res
      .json()
      .catch(() => ({ detail: "Failed to reset session" }));
    throw new Error(err.detail || `Failed to reset session`);
  }
  return res.json();
};

export const getExportUrl = (state: AgentState): string => {
  const id = encodeURIComponent(state.campaign_id ?? "");
  return `${API_BASE_URL}/api/campaign/export?campaign_id=${id}&revision=${state.revision}`;
};

export const getAssetUrl = (path: string): string => {
  const normalized = path.replace(/\\/g, "/");
  const idx = normalized.indexOf("outputs/");
  const cleanPath = idx !== -1 ? normalized.substring(idx + 8) : normalized;
  return `${API_BASE_URL}/api/campaign/assets/${cleanPath}`;
};

export const getSpendLog = async (): Promise<SpendLogEntry[]> => {
  const res = await fetch(`${API_BASE_URL}/api/campaign/spend-log${scope()}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error("Failed to fetch spend logs");
  }
  const rawLogs = await res.json();
  return rawLogs.map((log: Record<string, string | number>) => ({
    date: String(log["Date"] || log["date"] || ""),
    agent: String(log["Agent"] || log["agent"] || ""),
    tool: String(log["Tool / API"] || log["tool"] || ""),
    cost: log["Cost (\u20b9)"] || log["cost"] || 0.0,
    running_total: log["Running Total (\u20b9)"] || log["running_total"] || 0.0,
  }));
};

export const getExecutionTrace = async (): Promise<ExecutionLogEntry[]> => {
  const res = await fetch(`${API_BASE_URL}/api/campaign/logs/trace${scope()}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error("Failed to fetch execution trace");
  }
  return res.json();
};

export const getReadme = async (): Promise<string> => {
  const res = await fetch(`${API_BASE_URL}/api/campaign/readme${scope()}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error("Failed to fetch README");
  }
  const data = await res.json();
  return data.content || "";
};

export async function campaignHistory(): Promise<CampaignSummary[]> {
  const response = await fetch(API_BASE_URL + "/api/campaigns", {
    cache: "no-store",
  });
  if (!response.ok) throw new Error("Unable to load saved campaigns.");
  return response.json();
}

export async function reopenCampaign(
  id: string,
): Promise<CampaignStateResponse> {
  const response = await fetch(
    API_BASE_URL + "/api/campaigns/" + encodeURIComponent(id) + "/open",
    { method: "POST" },
  );
  if (!response.ok)
    throw new Error(
      "Cannot open this campaign. Check that generation has finished.",
    );
  return response.json();
}
