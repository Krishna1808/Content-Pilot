import Image from "next/image";
import { useState } from "react";
import { API_BASE_URL } from "../services/api";
import type { Brand } from "./BrandKit";

const defaults = {
  posters: true, reels: true, covers: true, corner: "Top right", size: 14, opacity: 85,
  duration: 15, captions: "Highlight", transition: "Crossfade", cover: "Opening",
  voice: 100, rate: 0, volume: 20, mood: "Off",
  products: [] as {id:string; name:string; angles?:string[]; clip?:string}[],
  tracks: {} as Record<string, { id: string; name: string }>,
};
export type Settings = typeof defaults;

export function campaignMedia(settings: Settings = defaults) {
  const { mood, tracks, ...media } = settings;
  return { ...media, track: tracks[mood]?.id || "" };
}

export function MediaSettings({brand, update, busy, setBusy}: {busy: boolean; setBusy: (busy: boolean) => void; brand: Brand; update: (s: Settings) => void}) {
  const s = { ...defaults, ...brand.media };
  const [format, preview] = useState<"posters" | "reels" | "covers">("reels");

  const [product, setProduct] = useState("");
  const [photoError, photoWarning] = useState("");
  const [error, warn] = useState("");
  const track = s.tracks[s.mood];
  const change = (fields: Partial<Settings>) => update({...s, ...fields});
  const select = (key: keyof Settings, label: string, choices: (string | number)[]) => (
    <label>{label}
      <select value={String(s[key])} onChange={e => change({[key]: key === "duration" ? Number(e.target.value) : e.target.value})}>
        {choices.map(c => <option key={c} value={c}>{c}{key === "duration" && " sec"}</option>)}
      </select>
    </label>
  );
  const slider = (key: "size" | "opacity" | "rate" | "volume" | "voice", label: string, min: number, max: number) => (
    <label>{label} · {s[key]}%
      <input type="range" min={min} max={max} value={s[key]} onChange={e => change({[key]:Number(e.target.value)})} />
    </label>
  );
  const name = product.trim();
  const duplicate = s.products.some(p=>p.name.toLowerCase()===name.toLowerCase());
  async function addSource(file:File,id:string,video:boolean){
    photoWarning("");setBusy(true);
    try{
      const res=await fetch(API_BASE_URL+(video?"/api/product-clips":"/api/products"),{method:"POST",body:file});
      const result=await res.json();
      if(!res.ok)throw Error(result.detail||"Upload failed");
      change({products:s.products.map(p=>p.id!==id?p:video?{...p,clip:result.id}:{...p,angles:[...(p.angles??[]),result.id]})});
    }catch(e){photoWarning((e as Error).message);}
    finally{setBusy(false);}
  }
  async function uploadPhoto(file:File) {
    photoWarning("");
    if (file.size > 10485760) return photoWarning("Choose an image up to 10 MB.");
    setBusy(true);
    try {
      const response = await fetch(API_BASE_URL+"/api/products", {method:"POST", body:file});
      const result = await response.json();
      if (!response.ok) throw Error(result.detail || "Could not save this photo.");
      change({products:[...s.products, {name,id:result.id}]});
      setProduct("");
    } catch(e) {
      photoWarning((e as Error).message);
    } finally { setBusy(false); }
  }
  async function upload(file: File) {
    warn("");
    if (file.size > 10485760) return warn("Choose a file under 10 MB.");
    setBusy(true);
    try {
      const response = await fetch(API_BASE_URL + "/api/music", { method:"POST", body:file });
      if (!response.ok) throw new Error();
      const result = await response.json();
      change({tracks: {...s.tracks, [s.mood]: {id:result.track, name:file.name}}});
    } catch {
      warn("Upload failed. Check your connection and choose an MP3 or WAV file.");
    } finally { setBusy(false); }
  }

  return <section className="media-settings">
    <fieldset disabled={busy} className="product-library">
      <h2>Product photos · {s.products.length}/12</h2>
      <p>Use the same product name in the brief. Matching shots use your photo, cropped for the layout. Finished posters go to your configured AI reviewers.</p>
      <div className="photo-list">
        {s.products.map(p=><div key={p.id}>
          <Image width={92} height={92} unoptimized src={API_BASE_URL+"/api/products/"+p.id} alt={p.name}/>
          <strong>{p.name}</strong>
          {p.angles?.map((id,i)=><button key={id} type="button" onClick={()=>change({products:s.products.map(row=>row.id===p.id?{...row,angles:p.angles?.filter(x=>x!==id)}:row)})}>
            <Image width={60} height={60} unoptimized src={API_BASE_URL+"/api/products/"+id} alt={"Angle "+(i+1)}/>Remove angle
          </button>)}
          {(p.angles?.length??0)<4&&<label>Add angle<input type="file" accept="image/jpeg,image/png,image/webp" onChange={e=>{const f=e.target.files?.[0];if(f)void addSource(f,p.id,false);e.target.value="";}}/></label>}
          {p.clip?<button type="button" onClick={()=>change({products:s.products.map(row=>row.id===p.id?{...row,clip:""}:row)})}>Remove reel clip</button>:<label>Add reel clip<input type="file" accept="video/mp4" onChange={e=>{const f=e.target.files?.[0];if(f)void addSource(f,p.id,true);e.target.value="";}}/></label>}
          <button type="button" aria-label={"Remove "+p.name} onClick={()=>change({products:s.products.filter(item=>item.id!==p.id)})}>Remove</button>
        </div>)}
      </div>
      {s.products.length < 12 && <div className="media-options">
        <label>Product name<input type="text" placeholder="e.g. Strawberry tart" value={product} maxLength={60}
          onKeyDown={e=>{if(e.key==="Enter") e.preventDefault();}}
          onChange={e=>setProduct(e.target.value)}/></label>
        <label>Choose photo<input type="file" accept="image/jpeg,image/png,image/webp" disabled={duplicate || name.length<2}
          onChange={e=>{const file=e.target.files?.[0]; if(file) void uploadPhoto(file); e.target.value="";}}/></label>
      </div>}
      {duplicate && <p role="alert">Remove the previous photo first or choose another name.</p>}
      {photoError && <p role="alert">{photoError}</p>}
      {busy && <p role="status">Processing upload…</p>}
      <p>Up to four alternate angles per item. Single-product reel shots prefer uploaded MP4 footage (40 MB maximum). The first 30 seconds are cropped vertically, muted and looped as needed.</p>
      <small>JPEG, PNG or WebP · 300 px minimum per side · up to 16 MP and 10 MB. Removing a photo here keeps the file for older campaigns. Save the brand to apply changes.</small>
    </fieldset>
    <div>
      <h2>Brand preview</h2>
      <div className="flex flex-wrap gap-1 my-3">
        {(["posters","reels","covers"] as const).map(key =>
          <button type="button" className="capitalize" key={key} aria-pressed={format === key} onClick={() => preview(key)}>{key}</button>)}
      </div>
      <div className="mark-preview" style={{aspectRatio:format === "posters" ? "4/5" : "9/16"}}>
        <Image src="/coffee_brewing.png" fill alt="" style={{objectFit:"cover"}} />
        {brand.logo && s[format] && <Image alt="Brand watermark" src={brand.logo} width={200} height={200} unoptimized style={{
          position:"absolute", objectFit:"contain", width:s.size+"%", height:"auto", maxHeight:s.size+"%",
          opacity:s.opacity/100, [s.corner.endsWith("left") ? "left" : "right"]:s.corner.endsWith("left") ? "6%" : "11%",
          ...(s.corner.startsWith("Top") ? {top:format==="posters"?"14%":"10%"} : {bottom:format==="reels"?"52%":"42%"})
        }} />}
        <div style={{background:brand.color,borderLeft:"5px solid "+brand.accent}}>
          <strong>{brand.name || "Your brand"}</strong>
          <span>A moment for coffee</span>
        </div>
      </div>
      <p>Sample layout. Placement adapts to the photo and text.</p>
    </div>
    <fieldset disabled={busy}>
      <h2>Logo watermark</h2>
      <div className="flex flex-wrap gap-4">
        {(["posters","reels","covers"] as const).map(key =>
          <label key={key} className="capitalize"><input type="checkbox" checked={s[key]} onChange={() => change({[key]:!s[key]})}/> {key}</label>)}
      </div>
      {!brand.logo && <p>Upload your logo above to see it here.</p>}
      <div className="media-options">
        {select("corner","Position",["Top left","Top right","Bottom left","Bottom right"])}
        {slider("size","Logo size",6,20)}
        {slider("opacity","Opacity",10,100)}
      </div>
      <h2>Reel direction</h2>
      <div className="media-options">
        {select("duration","Target length",[15,30,60])}
        {select("captions","Subtitles",["Highlight","Classic","Off"])}
        {select("transition","Transition",["Crossfade","Slide"])}
        {select("cover","Cover scene",["Opening","Closing"])}
        {slider("rate","Voice speed",-20,20)}
        {slider("voice","Voice volume",10,120)}
      </div>
      <h2>Soundtrack</h2>
      <div className="media-options">
        {select("mood","Your music",["Off","Calm","Upbeat","Cinematic"])}
        {s.mood !== "Off" && slider("volume","Music volume",0,60)}
      </div>
      {s.mood !== "Off" && <label className="break-all">
        {busy ? "Uploading…" : track?.name || "No track yet. Reels will use narration only."}
        <input type="file" accept="audio/mpeg,audio/wav,audio/x-wav" onChange={e => {
          const file = e.target.files?.[0];
          if (file) void upload(file);
          e.target.value = "";
        }}/>
        Upload music you have permission to use. MP3 or WAV, up to 10 MB per mood.
      </label>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  </section>;
}
