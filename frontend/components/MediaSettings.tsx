import Image from "next/image";
import { useState } from "react";
import { API_BASE_URL } from "../services/api";
import type { Brand } from "./BrandKit";

const defaults = {
  posters: true, reels: true, covers: true, corner: "Top right", size: 14, opacity: 85,
  duration: 15, captions: "Highlight", transition: "Crossfade", cover: "Opening",
  voice: 100, rate: 0, volume: 20, mood: "Off",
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
