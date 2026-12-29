import Image from "next/image";
import { useState, useEffect } from "react";
import { API_BASE_URL, getAssetUrl } from "../services/api";
import type { AgentState, ReelAsset } from "../services/types";

type Update = {state:AgentState; onChange:(s:AgentState)=>void};

export async function send(path:string, fields:object) {
  const response=await fetch(API_BASE_URL+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(fields)});
  const result=await response.json();
  if (!response.ok) throw Error(typeof result.detail==="string"?result.detail:"Check the selected items and try again.");
  return result;
}

export function JobControls({state,refresh}:{state:AgentState;refresh:()=>void}) {
  const [error,warn]=useState("");
  const [busy,setBusy]=useState(false);
  const mode=state.job_mode;
  if (!mode) return null;
  async function act(action:string){
    if(action==="cancel"&&!confirm("Cancel this run at the next checkpoint? You can restart the interrupted step later.")) return;
    setBusy(true);warn("");
    try {await send("/api/campaigns/"+state.campaign_id+"/job/"+action,{});refresh();}
    catch(e){warn((e as Error).message);}
    finally{setBusy(false);}
  }
  const paused=mode==="paused"||mode==="pausing";
  return <div className="actions tool-row">
    <strong>{mode==="running"?"Generating":mode}</strong>
    {mode!=="cancelling"&&<>
      <button disabled={busy} onClick={()=>act(paused?"resume":"pause")}>{paused?"Resume":"Pause"}</button>
      <button disabled={busy} onClick={()=>act("cancel")}>Cancel run</button>
    </>}
    <small>Changes take effect at the next checkpoint.</small>
    {error&&<p role="alert">{error}</p>}
  </div>;
}

export function ReviewBar({state,onChange,reel}:Update & {reel?:ReelAsset}){
  const [selected,pick]=useState<number[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,warn]=useState("");
  const days=reel?[reel.day]:selected;
  const items=[...(state.posts??[]),...(state.reels??[])].sort((a,b)=>a.day-b.day);
  if(!state.review_report||state.resume_stage) return null;
  async function act(action:string){
    const manual=action==="approve" && items.some(i=>days.includes(i.day)&&("video_file_path" in i||i.review_issue));
    if(manual&&!confirm("Confirm you watched the selected reels and checked any flagged designs before approving."))return;
    if(action==="regenerate"&&!confirm("Replace the selected AI photos and clear approvals? This uses image credits. The original versions stay in history."))return;
    const reason=action==="reject"?prompt("What should the next campaign improve?",""):"";
    if(reason===null)return;
    setBusy(true);warn("");
    try{
      const result=await send("/api/campaign/review",{campaign_id:state.campaign_id,revision:state.revision,days,action,manual,reason});
      onChange(result.state);pick([]);
    }catch(e){warn((e as Error).message);}
    finally{setBusy(false);}
  }
  return <div className={reel?"":"insight"}>
    {reel ? <div className="text-xs">
      <strong>{reel.locked?"Locked":reel.approved?"Approved":"Reel approval required"}</strong>
      <p>{reel.frame_warning === "" ? "12 frames checked for exposure and motion." : reel.frame_warning ?? "Older reel. Use Revalidate files in Costs & exports to run frame checks."}</p>
      {reel.feedback_reason&&<p>{reel.feedback_reason}</p>}
    </div>:<>
      <strong>Review together</strong>
      <div className="tool-row">{items.map(i=><label key={i.day}>
        <input type="checkbox" disabled={busy||i.locked} checked={days.includes(i.day)}
          onChange={e=>pick(e.target.checked?[...days,i.day]:days.filter(d=>d!==i.day))}/> Day {i.day} · {"video_file_path" in i?"Reel":"Post"}
      </label>)}</div>
    </>}
    <div className="tool-row">
      {!reel?.locked&&<>
        <button disabled={busy||!days.length} onClick={()=>act(reel?.approved?"undo":"approve")}>{reel?(reel.approved?"Undo approval":"Approve reel"):"Approve selected"}</button>
        <button disabled={busy||!days.length} onClick={()=>act("reject")}>Reject</button>
      </>}
      {reel?.approved&&<button disabled={busy} onClick={()=>act(reel.locked?"unlock":"lock")}>{reel.locked?"Unlock":"Lock reel"}</button>}
      {!reel&&<button disabled={busy||!days.length} onClick={()=>act("regenerate")}>Regenerate selected AI photos</button>}
      {busy&&<span>Saving…</span>}
      {error&&<span role="alert">{error}</span>}
    </div>
  </div>;
}

type Asset={cid:string;campaign:string;brand:string;day:number;kind:string;path:string;cover?:string;text:string};
export function AllMedia({open}:{open:(id:string)=>void}) {
  const [items,set]=useState<Asset[]>([]);
  const [query,search]=useState("");
  const [filter,show]=useState("");
  const [message,notify]=useState("Loading…");
  useEffect(()=>{
    fetch(API_BASE_URL+"/api/library",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error();return r.json();})
      .then(rows=>{set(rows);notify("");}).catch(()=>notify("Could not load media."));
  },[]);
  const visible=items.filter(i=>(!filter||filter===i.kind)&&[i.brand,i.campaign,i.text].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return <section className="kit">
    <h1>All media</h1>
    <div className="actions"><input type="search" aria-label="Find media" placeholder="Brand, campaign or caption" value={query} onChange={e=>search(e.target.value)}/>
    <select aria-label="Media type" value={filter} onChange={e=>show(e.target.value)}><option value="">All formats</option><option value="posts">Posters</option><option value="reels">Reels</option></select></div>
    <p>{message||visible.length+" items"}</p>
    <div className="archive-grid">{visible.map(i=><article key={i.cid+i.path} className="insight">
      {i.kind==="posts"?<Image unoptimized alt={i.text} src={getAssetUrl(i.path)} width={300} height={375}/>:<video controls preload="none" poster={i.cover?getAssetUrl(i.cover):undefined} src={getAssetUrl(i.path)}/>}
      <strong>{i.campaign} · Day {i.day}</strong>
      <p>{i.brand}</p>
      <div className="tool-row"><button onClick={()=>open(i.cid)}>Open campaign</button><a href={getAssetUrl(i.path)+"?download=true"}>Download</a></div>
    </article>)}</div>
  </section>;
}
