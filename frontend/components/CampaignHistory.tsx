import { send } from "./Controls";
import { Comparison } from "./Insights";
import { useEffect, useState } from "react";
import { ArrowRight, Plus, FolderOpen } from "lucide-react";
import { campaignHistory } from "../services/api";
import type { CampaignSummary } from "../services/types";

export function CampaignHistory({
  active,
  online,
  busy,
  select,
}: {
  active?: string;
  online: boolean;
  busy: boolean;
  select: (id?: string) => void;
}) {
  const [rows, setRows] = useState<CampaignSummary[] | null>(null);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [trash,bin]=useState(false);
  const [working,work]=useState(false);
  async function manage(row:CampaignSummary,action:string){
    if(action==="trash"&&!confirm("Move "+row.name+" to trash? Its media will be hidden until restored."))return;
    if(action==="purge"&&prompt("Permanently delete the campaign and its local media? Type DELETE to confirm.")!=="DELETE")return;
    work(true);setError("");
    try{
      const result=await send("/api/library/"+action,{campaign_id:row.id,revision:row.revision});
      setRows(await campaignHistory());
      if(action==="duplicate")select(result.id);
      if(action==="trash"&&active===row.id)select();
    }catch(e){setError((e as Error).message);}
    finally{work(false);}
  }
  const [brand, setBrand] = useState("");
  useEffect(() => {
    if (!online) return;
    let ignore = false;
    campaignHistory()
      .then((data) => {
        if (!ignore) {
          setRows(data);
          setError("");
        }
      })
      .catch(() => {
        if (!ignore)
          setError("Could not load history. Reconnect and try again.");
      });
    return () => {
      ignore = true;
    };
  }, [online, busy]);
  const brands = new Map(
    rows?.map((row) => [row.brand_id, row.brand] as const),
  );
  const filtered = rows?.filter(
    (row) =>
      !!row.trashed===trash && (!brand || brand === row.brand_id) &&
      (row.name + " " + row.brand)
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  return (
    <div className="kit library">
      <h1>Campaign history</h1>
      <p>
        Reopen a saved campaign with its strategy, calendar and media. Your
        selected brand stays in place for new briefs.
      </p>
      {!online ? (
        <p>Connect to the local backend to see your campaigns.</p>
      ) : (
        <>
          <div className="actions">
            <input
              type="search"
              aria-label="Search campaigns"
              value={search}
              placeholder="Search by campaign or brand"
              onChange={(e) => setSearch(e.target.value)}
            />
            <select
              aria-label="Filter by brand"
              value={brand}
              onChange={(e) => setBrand(e.target.value)}
            >
              <option value="">All brands</option>
              {[...brands].map(([id, name]) => (
                <option value={id} key={id}>
                  {name}
                </option>
              ))}
            </select>
            <button aria-pressed={trash} onClick={()=>bin(!trash)}>{trash?"Show active":"Trash"}</button>
            <button className="save" disabled={working} onClick={() => select()}>
              <Plus size={17} />
              New campaign
            </button>
          </div>
          {filtered && <Comparison rows={filtered} />}
          <p>Campaign files · {((filtered??[]).reduce((sum,r)=>sum+(r.bytes??0),0)/1048576).toFixed(1)} MB</p>
          {error && <p role="alert">{error}</p>}
          {!filtered ? (
            <p>Loading campaigns…</p>
          ) : !filtered.length ? (
            <p>
              {rows?.length
                ? "No matches. Try a different name or brand."
                : "Campaigns are saved here when you generate a strategy."}
            </p>
          ) : (
            filtered.map((row) => (
              <div key={row.id}>
              <button
                className="record"
                key={row.id}
                disabled={working||trash}
                onClick={() => select(row.id)}
              >
                <FolderOpen />
                <span>
                  <strong>{row.name}</strong>
                  <small>
                    {row.brand} ·{" "}
                    {new Date(row.created).toLocaleDateString(undefined, {
                      dateStyle: "medium",
                    })}
                  </small>
                </span>
                <span>
                  {row.posts} posts · {row.reels} reels
                  <small>
                    {row.id === active ? "Active · " : ""}
                    {busy && row.id === active ? "Generating" : row.status}
                  </small>
                </span>
                <ArrowRight size={18} />
              </button>
              <div className="tool-row">
                <small>{((row.bytes??0)/1048576).toFixed(1)} MB</small>
                {trash?<><button disabled={working} onClick={()=>manage(row,"restore")}>Restore</button>
                <button disabled={working} onClick={()=>manage(row,"purge")}>Delete permanently</button></>:
                <><button disabled={working||!row.reels} onClick={()=>manage(row,"duplicate")}>Duplicate</button>
                <button disabled={working} onClick={()=>manage(row,"trash")}>Move to trash</button></>}
              </div></div>
            ))
          )}
        </>
      )}
    </div>
  );
}
