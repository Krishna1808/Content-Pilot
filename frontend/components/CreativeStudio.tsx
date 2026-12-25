import { useEffect, useRef, useState } from "react";
import { API_BASE_URL, getAssetUrl } from "../services/api";
import type { AgentState, PostAsset } from "../services/types";
import { Download, SlidersHorizontal, X } from "lucide-react";

type Props = {state: AgentState; post: PostAsset; onChange: (state: AgentState) => void};

export function CreativeStudio({state, post, onChange}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const brand = state.business_details;
  const brief = post.creative_brief;
  const initial = {
    layout: brief?.layout ?? "cover",
    typography: brief?.typography ?? brand.typography ?? "Editorial",
    color: brief?.color ?? brand.color ?? "#37473a",
    accent: brief?.accent ?? brand.accent ?? "#ebd5ac",
    headline: brief?.headline ?? brand.name,
    cta: brief?.cta ?? "Learn more",
    caption: post.caption,
  };
  const [form, setForm] = useState(initial);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [preview, setPreview] = useState("");
  const photo = getAssetUrl(post.image_file_path);
  const dirty = JSON.stringify(form) !== JSON.stringify(initial);
  const designChanged = JSON.stringify({...form, caption:initial.caption}) !== JSON.stringify(initial);
  const endpoint = API_BASE_URL + "/api/campaign/posts/" + post.day + "/studio";
  const payload = JSON.stringify({...form, revision:state.revision, campaign_id:state.campaign_id, version:post.image_file_path});
  const review = state.review_report?.checks.find(c=>c.item === "Day "+post.day+" Gemini poster review" || c.item === "Day "+post.day+" Groq poster review" || c.item==="Gemini poster review");

  useEffect(()=>{
    if (!open || busy || !designChanged) return;
    const abort = new AbortController();
    let url = "";
    const timer = setTimeout(async()=>{
      try {
        const res = await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({...JSON.parse(payload),action:"preview"}),signal:abort.signal});
        if(!res.ok) throw Error("Preview unavailable. Check text lengths and required fields.");
        const blob = await res.blob();
        if(!abort.signal.aborted) {
          url = URL.createObjectURL(blob);
          setPreview(url);
          setError("");
        }
      } catch(e) { if(!abort.signal.aborted) setError((e as Error).message); }
    },400);
    return ()=>{clearTimeout(timer);abort.abort();if(url)URL.revokeObjectURL(url);};
  },[payload,endpoint,open,busy,designChanged]);

  async function act(action:string) {
    const manual = action === "approve" && !!post.review_issue;
    if (manual && !window.confirm(post.review_issue + "\n\nHave you checked this poster yourself and approved it for export?")) return;
    setBusy(action);
    setError("");
    try {
      if(action==="download"){
        const response = await fetch(photo);
        if(!response.ok) throw Error("Photo unavailable");
        const link=document.createElement("a");
        link.href=URL.createObjectURL(await response.blob());
        link.download="post-day-"+post.day+".png";
        link.click();
        setTimeout(()=>URL.revokeObjectURL(link.href),5000);
        return;
      }
      const res=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({...JSON.parse(payload),action,manual_review:manual})});
      const result=await res.json();
      if(!res.ok) throw Error(typeof result.detail==="string"?result.detail:"Please check the fields.");
      onChange(result.state);
      dialog.current?.close();
    } catch(e){setError((e as Error).message);}
    finally {setBusy("");}
  }
  const button="inline-flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs font-bold border border-current/20 disabled:opacity-50";
  const primary=button+" bg-[var(--ink)] text-[var(--canvas)]";
  return <>
    {!review && post.review_issue && <p className="text-xs">{post.review_issue}</p>}
    {review && <p className="text-xs leading-relaxed"><strong>{review.item.includes("Groq") ? "Groq" : "Gemini"} · {review.status}</strong> {review.note}</p>}
    <div className="flex flex-wrap gap-2">
      <button disabled={!!busy} className={primary} onClick={()=>{setForm(initial);setError("");setPreview("");setOpen(true);dialog.current?.showModal();}}><SlidersHorizontal size={14}/>Edit post</button>
      <button disabled={!!busy} className={button} onClick={()=>act(post.approved?"unapprove":"approve")}>{post.approved?"Undo approval":post.review_issue?"Approve manually":"Approve"}</button>
      <button disabled={!!busy} className={button} onClick={()=>act("download")}><Download size={14}/>PNG</button>
    </div>
    {!open && error && <p role="alert">{error}</p>}
    <dialog ref={dialog} onClose={()=>setOpen(false)} onCancel={e=>{if(busy)e.preventDefault();}}
      className="m-auto w-[94vw] max-w-4xl rounded-3xl bg-[var(--panel)] text-[var(--ink)] backdrop:bg-black/50">
      <div className="flex items-center justify-between px-6 py-4 border-b border-current/10">
        <h2 className="text-xl font-bold">Creative Studio · Day {post.day}</h2>
        <button aria-label="Close editor" disabled={!!busy} onClick={()=>dialog.current?.close()}><X/></button>
      </div>
      <div className="grid md:grid-cols-2">
        <div className="bg-[var(--canvas)] p-6 grid place-items-center">
          <img className="w-full max-w-80 rounded-xl shadow-lg" alt="Poster preview" src={designChanged && preview || photo}/>
        </div>
        <fieldset disabled={!!busy} className="p-6 grid gap-4 text-xs font-semibold">
          <div className="grid grid-cols-3 gap-2">
            {["cover","split","arch","frame","banner","circle"].map(layout=>
              <button key={layout} aria-pressed={form.layout===layout} className={(form.layout===layout?primary:button)+" capitalize"} onClick={()=>setForm({...form,layout})}>{layout}</button>)}
          </div>
          {(["headline","cta","caption"] as const).map(k=><label key={k} className="grid gap-1">
            {{headline:"Headline",cta:"Call to action",caption:"Caption"}[k]}
            <textarea className="border border-current/20 p-2 rounded-lg font-normal" rows={k==="caption"?4:1} maxLength={k==="caption"?400:100} value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})}/>
          </label>)}
          <div className="flex gap-4 flex-wrap">
            <select aria-label="Typography" value={form.typography} onChange={e=>setForm({...form,typography:e.target.value})}><option>Editorial</option><option>Modern</option></select>
            {(["color","accent"] as const).map(k=><label key={k} className="grid gap-1">{k==="color"?"Primary":"Accent"}<input type="color" value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})}/></label>)}
          </div>
          <p role="status">{busy?"Rendering and reviewing…":error || "Caption edits keep the photo and its visual review. Saving clears approval. Regenerating uses image credits."}</p>
          <div className="flex flex-wrap gap-2">
            <button className={primary} disabled={!dirty} onClick={()=>act("save")}>Save edits</button>
            <button className={button} onClick={()=>act("regenerate")}>Regenerate photo & save</button>
          </div>
        </fieldset>
      </div>
    </dialog>
  </>;
}
