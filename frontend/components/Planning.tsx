import { useState } from "react";
import { API_BASE_URL, getAssetUrl } from "../services/api";
import type { AgentState, CalendarDay, ReelAsset } from "../services/types";

type Props = {state: AgentState; onChange: (next: AgentState) => void};

async function save({state,onChange}: Props, route: string, fields: object) {
  const res = await fetch(API_BASE_URL + "/api/campaign/" + route, {
    method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({campaign_id:state.campaign_id,revision:state.revision,...fields}),
  });
  const result = await res.json();
  if (!res.ok) throw Error(typeof result.detail === "string" ? result.detail : "Check the fields and try again.");
  onChange(result.state);
}

function iso(date: Date) {
  return date.toISOString().slice(0,10);
}
function shift(date: Date, days:number) {
  const next = new Date(date);
  next.setUTCDate(next.getUTCDate()+days);
  return next;
}

export function Schedule(props: Props) {
  const days = props.state.content_plan?.days ?? [];
  const initial = days.find(d=>d.scheduled)?.scheduled?.slice(0,10);
  const [cursor, view] = useState(()=>initial ? new Date(initial) : new Date());
  const [month, monthly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, warn] = useState("");
  const first = month ? new Date(Date.UTC(cursor.getUTCFullYear(),cursor.getUTCMonth(),1)) : cursor;
  const start = shift(first,-((first.getUTCDay()+6)%7));
  const dates = Array.from({length:month?42:7},(_,i)=>shift(start,i));
  const label = (d:Date) => d.toLocaleDateString(undefined,{timeZone:"UTC",month:"short",day:"numeric"});
  function move(step:number) {
    view(month ? new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth()+step,1)) : shift(cursor,step*7));
  }
  async function schedule(d: CalendarDay, scheduled: string) {
    if (busy || !scheduled) return;
    warn(""); setBusy(true);
    try {
      await save(props,"calendar/"+d.day,{scheduled});
      view(new Date(scheduled.slice(0,10)));
    } catch(e) {warn((e as Error).message);}
    finally {setBusy(false);}
  }
  return <section className="insight planning">
    <div className="flex flex-wrap gap-2 items-center">
      <button aria-label="Previous period" onClick={()=>move(-1)}>←</button>
      <strong>{month ? first.toLocaleDateString(undefined,{timeZone:"UTC",month:"long",year:"numeric"}) :
        label(start)+" – "+label(dates[6])+" "+dates[6].getUTCFullYear()}</strong>
      <button aria-label="Next period" onClick={()=>move(1)}>→</button>
      <button aria-pressed={!month} onClick={()=>monthly(false)}>Week</button>
      <button aria-pressed={month} onClick={()=>monthly(true)}>Month</button>
    </div>
    <p>Drag a creative to a date or set its time below. Times are local to your audience. This plan does not publish posts.</p>
    <div className="overflow-x-auto">
      <div className="date-grid">
        {["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].map(name=><strong key={name}>{name}</strong>)}
        {dates.map(date=><div key={iso(date)} onDragOver={e=>e.preventDefault()} onDrop={e=>{
          e.preventDefault();
          const d=days.find(day=>String(day.day)===e.dataTransfer.getData("application/x-pilot-day"));
          if(d) void schedule(d,iso(date)+"T"+(d.scheduled?.slice(11) || "12:30"));
        }}>
          {label(date)}
          {days.filter(d=>d.scheduled?.startsWith(iso(date))).map(d=>
            <button key={d.day} draggable={!busy} disabled={busy}
              onDragStart={e=>e.dataTransfer.setData("application/x-pilot-day",String(d.day))}
              onClick={()=>document.getElementById("slot-"+d.day)?.focus()}>
              {d.scheduled?.slice(11)} · {d.format}<br/>{d.topic}
            </button>)}
        </div>)}
      </div>
    </div>
    {error && <p role="alert">{error}</p>}
    {days.map(d=><form className="slot" key={d.day+"-"+d.scheduled} onSubmit={e=>{
      e.preventDefault(); void schedule(d,String(new FormData(e.currentTarget).get("slot")));
    }}>
      <div><strong>Day {d.day} · {d.topic}</strong>
        {d.timing_reason && <small>{d.timing_reason}</small>}
        {d.seasonal_idea && <details><summary>Seasonal idea to verify</summary>{d.seasonal_idea}</details>}
      </div>
      <input id={"slot-"+d.day} type="datetime-local" required name="slot" aria-label={"Day "+d.day+" date and time"} defaultValue={d.scheduled}/>
      <button disabled={busy}>Set time</button>
    </form>)}
  </section>;
}

export function ReelEditor(props:Props & {reel:ReelAsset}) {
  const {reel} = props;
  const [durations,trim]=useState(()=>reel.scene_plan?.map(s=>Number(s.duration_sec.toFixed(2)))??[]);
  const [timed,manual]=useState(false);
  const [scene, select] = useState(0);
  const [busy,setBusy] = useState(false);
  const [error,warn] = useState("");
  if (!reel.scene_files?.length) return <small>Scene editing requires a reel generated with saved source images.</small>;
  return <details className="insight planning">
    <summary>Edit reel · v{(reel.history?.length ?? 0)+1}</summary>
    <form onSubmit={async e=>{
      e.preventDefault();
      const fields = Object.fromEntries(new FormData(e.currentTarget));
      setBusy(true); warn("");
      try { await save(props,"reels/"+reel.day+"/edit",{...fields,durations:timed?durations:null, scene:scene || null}); }
      catch(e) {warn((e as Error).message);}
      finally {setBusy(false);}
    }}>
      <fieldset disabled={busy}>
        <label>Opening title<input name="opening" required maxLength={70} defaultValue={reel.scene_plan[0]?.subtitle}/></label>
        <label>Narration and synced subtitles<textarea name="voice" required maxLength={1600} rows={5} defaultValue={reel.voiceover_text}/></label>
        <label>Closing title<input name="closing" required maxLength={70} defaultValue={reel.scene_plan.at(-1)?.subtitle}/></label>
        <strong>Shot timing · {durations.reduce((a,b)=>a+b,0).toFixed(1)}s</strong>
        <div className="flex gap-1">{durations.map((n,i)=><span key={i} style={{flex:n,background:"var(--soft)",padding:6}}>{i+1}</span>)}</div>
        {durations.map((n,i)=><label key={i}>Shot {i+1} · {n}s
          <input type="range" min="1.5" max="60" step=".1" value={n} onChange={e=>{manual(true);trim(durations.map((v,j)=>i===j?Number(e.target.value):v));}}/>
        </label>)}
        <small>Changing timing overrides automatic cuts. The last shot extends to preserve narration and the 15-second minimum.</small>
        <label>Images<select value={scene} onChange={e=>select(Number(e.target.value))}>
          <option value={0}>Keep all shots</option>
          {reel.scene_plan.map(s=><option key={s.scene} value={s.scene}>Replace shot {s.scene} · {s.role}</option>)}
        </select></label>
        {scene>0 && <label>New image description<textarea key={scene} name="prompt" required maxLength={500}
          defaultValue={reel.scene_plan[scene-1].image_prompt || reel.scene_plan[scene-1].description}/></label>}
        <button>{busy?"Rendering and reviewing…":"Render new version"}</button>
        <small>Uses narration and review services. Replacing a shot also uses one image generation. Keep this page open.</small>
      </fieldset>
    </form>
    {error && <p role="alert">{error}</p>}
    {reel.history?.map((v,i)=><details key={v.video_file_path}>
      <summary>Compare with v{i+1}</summary>
      <video controls preload="none" src={getAssetUrl(v.video_file_path)} className="w-full"/>
      <p>{v.voiceover_text}</p>
    </details>)}
  </details>;
}
