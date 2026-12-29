import { MediaSettings, type Settings } from "./MediaSettings";
import Image from "next/image";
import { useState } from "react";
import { Plus, ArrowRight } from "lucide-react";

export const blankBrand = {
  id: "",
  name: "",
  category: "",
  location: "",
  usp: "",
  tone: "",
  audience: "",
  color: "#5c6f59",
  accent: "#c5a880",
  logo: "",
  typography: "Editorial",
};
export type Brand = typeof blankBrand & { media?: Settings };
export type Profiles = { revision?:number; items: Brand[]; selected: string };
export const storageKey = "content-pilot-brands-v1";
const inputs = [
  ["name", "Brand name", "e.g. Field Notes"],
  ["category", "Industry", "Independent stationery"],
  ["location", "Market or location", "India · online"],
  ["tone", "Brand voice", "Warm, direct and playful"],
  ["audience", "Target audience", "Who are you trying to reach?"],
  [
    "usp",
    "What makes you different?",
    "Describe your products and what sets them apart.",
  ],
] as const;

export function BrandKit({
  profiles,
  save,
  go,
}: {
  profiles: Profiles;
  save: (next: Profiles) => Promise<void>;
  go: (id: string) => void;
}) {
  const current = profiles.items.find((b) => b.id === profiles.selected);
  const [draft, set] = useState<Brand>(current || blankBrand);
  const [uploading, setUploading] = useState(false);
  const [message, notify] = useState("");
  function edit(fields: Partial<Brand>) {
    set((prev) => ({ ...prev, ...fields }));
    notify("");
  }
  function choose(next: Brand) {
    if (uploading) return notify("Wait for the media upload to finish.");
    const original =
      profiles.items.find((b) => b.id === draft.id) || blankBrand;
    if (
      JSON.stringify(original) !== JSON.stringify(draft) &&
      !confirm("Discard unsaved changes?")
    )
      return;
    set(next);
    notify("");
  }
  const dirty = JSON.stringify(draft) !== JSON.stringify(current);
  return (
    <div className="kit">
      <h1>Brand Kit</h1>
      <p>
        Save your brand identity in this workspace. Choose a profile for your next
        campaign.
      </p>
      <div className="actions">
        {profiles.items.map((b) => (
          <button
            key={b.id}
            aria-pressed={draft.id === b.id}
            onClick={() => choose(b)}
          >
            {b.name}
          </button>
        ))}
        <button onClick={() => choose(blankBrand)}>
          <Plus size={16} />
          Add brand
        </button>
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (uploading) return;
          const item = { ...draft, id: draft.id || crypto.randomUUID() };
          for (const [key] of inputs) {
            item[key] = item[key].trim();
            if (!item[key]) return notify("Please fill in every brand detail.");
          }
          if (
            profiles.items.some(
              (b) =>
                b.id !== item.id &&
                b.name.toLowerCase() === item.name.toLowerCase(),
            )
          )
            return notify("This brand name is already in use.");
          try {
            await save({
              items: [...profiles.items.filter((b) => b.id !== item.id), item],
              selected: item.id,
            });
            set(item);
            notify("Saved for your next campaign.");
          } catch {
            notify(
              "Unable to save. Check the connection and refresh if another tab changed your brands.",
            );
          }
        }}
      >
        <div className="fields">
          {inputs.map(([key, label, example]) => (
            <label key={key}>
              {label}
              <input
                required
                maxLength={key === "usp" ? 500 : 120}
                value={draft[key]}
                placeholder={example}
                onChange={(e) => edit({ [key]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <div className="identity" style={{ borderTopColor: draft.color }}>
          {draft.logo && <Image unoptimized width={80} height={80} src={draft.logo} alt="Logo preview" />}
          <h2>{draft.name || "Your brand"}</h2>
          <p>
            {draft.category || "Industry"} · {draft.location || "Market"}
          </p>
          <div className="fields">
            {(["color", "accent"] as const).map((k) => (
              <label key={k}>
                {k === "color" ? "Primary" : "Accent"}
                <input
                  type="color"
                  value={draft[k]}
                  onChange={(e) => edit({ [k]: e.target.value })}
                />
                {draft[k]}
              </label>
            ))}
          </div>
          <label>
            Poster typography
            <select value={draft.typography || "Editorial"}
              onChange={(e) => edit({ typography: e.target.value })}>
              <option>Editorial</option>
              <option>Modern</option>
            </select>
          </label>
          <label>
            Logo · PNG or JPEG, up to 500 KB
            <input
              key={draft.id}
              type="file"
              accept="image/png,image/jpeg"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (!file) return;
                if (
                  !["image/png", "image/jpeg"].includes(file.type) ||
                  file.size > 500000
                )
                  return notify("Choose a PNG or JPEG under 500 KB.");
                const reader = new FileReader();
                reader.onload = () => edit({ logo: String(reader.result) });
                reader.readAsDataURL(file);
              }}
            />
          </label>
          {draft.logo && (
            <button type="button" onClick={() => edit({ logo: "" })}>
              Remove logo
            </button>
          )}
        </div>
        <MediaSettings busy={uploading} setBusy={setUploading} key={draft.id} brand={draft} update={(media) => edit({ media })} />
        <div className="actions">
          <button disabled={uploading} className="save">Save & use brand</button>
          {current && !dirty && (
            <button type="button" onClick={() => go("generate")}>
              Open campaign builder <ArrowRight size={16} />
            </button>
          )}
          <span role="status">{message}</span>
        </div>
      </form>
    </div>
  );
}
