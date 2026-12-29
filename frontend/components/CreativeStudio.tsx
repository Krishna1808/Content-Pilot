import { Score } from "./Insights";
import Image from "next/image";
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
    product: "",
    focus_x:brief?.focus_x??50, focus_y:brief?.focus_y??50,
  };
  const [form, setForm] = useState(initial);
  const [discard, setDiscard] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const history = post.history ?? [];
  const previous = selected === null ? undefined : history[selected];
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

  useEffect(() => {
    if (!open || (!dirty && !busy)) return;
    function guard(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [open, dirty, busy]);

  function closeEditor() {
    if (busy) return;
    if (dirty) setDiscard(true);
    else dialog.current?.close();
  }

  async function act(action:string) {
    const reason=action==="reject"?prompt("What should we change next time?",""):"";
    if(reason===null)return;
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
        body:JSON.stringify({...JSON.parse(payload),action,reason,manual_review:manual,history_index:selected})});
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
    {!!post.product_names?.length && <p className="text-xs font-semibold">Brand photos · {post.product_names.join(" + ")}</p>}
    {post.feedback_reason && <p className="text-xs">Feedback · {post.feedback_reason}</p>}
    <Score review={review} post={post}/>
    {!review && post.review_issue && <p className="text-xs">{post.review_issue}</p>}
    {review && <p className="text-xs leading-relaxed"><strong>{review.item.includes("Groq") ? "Groq" : "Gemini"} · {review.status}</strong> {review.note}</p>}
    <div className="flex flex-wrap gap-2">
      <button disabled={!!busy || post.locked} className={primary} onClick={()=>{setForm(initial);setSelected(null);setDiscard(false);setError("");setPreview("");setOpen(true);dialog.current?.showModal();}}><SlidersHorizontal size={14}/>Edit post</button>
      <button disabled={!!busy || post.locked} className={button} onClick={()=>act(post.approved?"unapprove":"approve")}>{post.approved?"Undo approval":post.review_issue?"Approve manually":"Approve"}</button>
      {post.approved ? <button disabled={!!busy} className={button} onClick={()=>act(post.locked?"unlock":"lock")}>{post.locked?"Unlock":"Lock post"}</button> :
        <button disabled={!!busy} className={button} onClick={()=>act(post.feedback==="rejected"?"unapprove":"reject")}>{post.feedback==="rejected"?"Undo rejection":"Reject"}</button>}
      <button disabled={!!busy} className={button} onClick={()=>act("download")}><Download size={14}/>PNG</button>
    </div>
    {!open && error && <p role="alert">{error}</p>}
    <dialog ref={dialog} aria-label={"Creative Studio day " + post.day}
      onClose={()=>setOpen(false)} onCancel={e=>{e.preventDefault();closeEditor();}}
      className="post-editor m-auto w-[94vw] max-w-4xl rounded-3xl bg-[var(--panel)] text-[var(--ink)] backdrop:bg-black/50">
      <div className="sticky top-0 z-10 bg-[var(--panel)] flex items-center justify-between px-4 md:px-6 py-3 border-b border-current/10">
        <h2 className="text-xl font-bold">Creative Studio · Day {post.day}</h2>
        <button aria-label="Close editor" disabled={!!busy} onClick={closeEditor}><X/></button>
      </div>
      {discard ? <div role="alert" className="p-6 space-y-4">
        <h3 className="font-bold">Discard unsaved edits?</h3>
        <p>Your last saved version will stay in the campaign.</p>
        <div className="flex flex-wrap gap-3">
          <button className={primary} onClick={()=>setDiscard(false)}>Keep editing</button>
          <button className={button} onClick={()=>dialog.current?.close()}>Discard edits</button>
        </div>
      </div> : <>
      {history.length > 0 && <div className="px-4 py-3 flex flex-wrap gap-2 items-center text-sm">
        <label className="font-semibold" htmlFor={"history-"+post.day}>Version history</label>
        <select id={"history-"+post.day} disabled={!!busy || dirty} value={selected ?? ""}
          className="min-w-0 max-w-full rounded-lg border border-current/20 p-2"
          onChange={e=>{setError("");setSelected(e.target.value==="" ? null : Number(e.target.value));}}>
          <option value="">Current · v{history.length + 1}</option>
          {history.map((v,i)=><option key={i} value={i}>v{i+1} · {new Date(v.archived_at).toLocaleString()}</option>).reverse()}
        </select>
        {dirty && <small>Save or reset edits to browse history.</small>}
      </div>}
      <div className="grid md:grid-cols-2">
        <div className="bg-[var(--canvas)] p-6 grid place-items-center">
          <Image unoptimized draggable={false} onPointerDown={e=>{if(!previous)e.currentTarget.setPointerCapture(e.pointerId);}}
            onPointerMove={e=>{
              if(previous||!e.currentTarget.hasPointerCapture(e.pointerId))return;
              const rect=e.currentTarget.getBoundingClientRect();
              const clamp=(n:number)=>Math.max(0,Math.min(100,Math.round(n)));
              setForm({...form,focus_x:clamp(100*(e.clientX-rect.left)/rect.width),focus_y:clamp(100*(e.clientY-rect.top)/rect.height)});
            }}
            width={1080} height={1350} className="w-full max-w-80 rounded-xl shadow-lg cursor-crosshair touch-none" alt="Poster preview" src={previous ? getAssetUrl(previous.image_file_path) : designChanged && preview || photo}/>
        </div>
        {previous ? <div className="p-5 space-y-4 text-sm">
          <h3 className="font-bold">Saved version {(selected ?? 0)+1}</h3>
          <p className="whitespace-pre-wrap break-words">{previous.caption}</p>
          <p>Restoring saves a new version, clears approval and reruns review. Your current version stays in history.</p>
          <p role="status">{busy ? "Restoring and reviewing…" : error}</p>
          <div className="flex flex-wrap gap-2">
            <button className={primary} disabled={!!busy} onClick={()=>act("restore")}>Restore this version</button>
            <button className={button} disabled={!!busy} onClick={()=>setSelected(null)}>Back to current</button>
          </div>
        </div> : <fieldset disabled={!!busy} className="p-6 grid gap-4 text-xs font-semibold">
          {!!state.media?.products?.length && <label className="grid gap-1">Photo source
            <select value={form.product} onChange={e=>setForm({...form,product:e.target.value})}>
              <option value="">Keep current image</option>
              {state.media.products.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>}
          <div>Drag on the preview to move the crop focus. Only cropped axes change.
            {(["focus_x","focus_y"] as const).map(k=><label key={k} className="grid gap-1 mt-2">{k==="focus_x"?"Horizontal":"Vertical"} · {form[k]}%
            <input type="range" min="0" max="100" value={form[k]} onChange={e=>setForm({...form,[k]:Number(e.target.value)})}/></label>)}
          </div>
          <div className="grid grid-cols-3 gap-2">
            {["cover","split","arch","frame","banner","circle","journal","postcard","triptych","ticket"].map(layout=>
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
            {dirty && <button className={button} onClick={()=>{setForm(initial);setPreview("");setError("");}}>Reset edits</button>}
            <button className={primary} disabled={!dirty} onClick={()=>act("save")}>Save edits</button>
            <button className={button} disabled={!!form.product} onClick={()=>act("regenerate")}>Regenerate photo & save</button>
          </div>
        </fieldset>}
      </div>
      </>}
    </dialog>
  </>;
}
