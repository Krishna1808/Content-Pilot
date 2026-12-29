import type { AgentState, CampaignSummary, ComplianceCheck, PostAsset } from "../services/types";

const dimensions: [string, string, number][] = [
  ["appeal","Visual appeal",25], ["brand","Brand fit",20], ["effectiveness","Marketing clarity",20],
  ["readability","Readability",15], ["cta","Call to action",10], ["originality","Originality",10],
];

export function Score({review, post}: {review?: ComplianceCheck; post: PostAsset}) {
  return <>
    {post.repeats?.map(r => <p key={r.field} className="text-xs">Similar {r.field} in {r.source}. Try a different angle.</p>)}
    {review && <details className="insight">
      <summary>AI poster score · {review.score == null ? "Unavailable" : review.score + "/100"}</summary>
      {review.scores ? <>
        {dimensions.map(([key,label,weight]) => <div key={key}>
          <div className="score-line">
            <span>{label} · {weight}%</span><progress value={review.scores?.[key]} max="100" />
            <strong>{review.scores?.[key]}</strong>
          </div>
          {review.evidence?.[key] && <p className="score-reason">{review.evidence[key]}</p>}
        </div>)}
        {review.suggestion && <p>{review.suggestion}</p>}
        <small>Weighted visual estimate. Actual reach and conversions are unknown.</small>
      </> : <p>This review has no complete rating. You can still review the poster manually.</p>}
    </details>}
  </>;
}

export function StrategyInsights({state}: {state: AgentState}) {
  const ideas = state.strategy?.recommendations ?? [];
  const past = state.memory ?? [];
  return <section className="insight">
    <h3>Campaign memory</h3>
    {past.length ? past.map((h,i) => <details key={i}>
      <summary>{h.name} · {h.posts.filter(p=>p.feedback==="approved").length} approved · {h.posts.filter(p=>p.feedback==="rejected").length} rejected</summary>
      <p>{h.topics.join(" · ")}</p>
    </details>) : <p>No previous campaign used. Save and reuse a Brand Kit profile to build history.</p>}
    {ideas.length > 0 && <>
      <h3>Ideas to consider</h3>
      <div className="insight-grid">{ideas.map((r,i)=><article key={i}>
        <strong>{r.stage}</strong><p>{r.idea}</p><small>{r.reason}</small>
      </article>)}</div>
      <small>Suggestions only. Confirm any offer in the brief before promoting it.</small>
    </>}
  </section>;
}

export function Overview({state}: {state:AgentState}) {
  const posts = state.posts ?? [];
  if (!posts.length) return null;
  const rated = state.review_report?.checks.filter(c=>c.score!=null && c.scores) ?? [];
  const mean = (key?:string) => rated.length ? Math.round(rated.reduce((n,c)=>n+(key ? c.scores![key] : c.score!),0)/rated.length)+"/100" : "—";
  const stats = [
    ["AI poster score",mean()],["Brand fit",mean("brand")],
    ["Approved", Math.round(100*posts.filter(p=>p.approved).length/posts.length)+"%"],
    ["Repeated copy",posts.filter(p=>p.repeats?.length).length],
  ];
  return <section className="insight">
    <h3>Creative review</h3>
    <div className="insight-grid">{stats.map(([label,value])=><article key={label}>{label}<b>{value}</b></article>)}</div>
    <small>AI estimates cover {rated.length} of {posts.length} posters. See individual suggestions in the gallery.</small>
  </section>;
}

export function Comparison({rows}:{rows:CampaignSummary[]}) {
  const campaigns = rows.filter(r=>r.posts).slice(0,6);
  if (!campaigns.length) return null;
  return <details className="insight" open>
    <summary>Compare recent campaigns</summary>
    <div className="overflow-x-auto">
      <table><thead><tr>{["Campaign","AI score","Brand fit","Rated","Approved","API calls"].map(h=><th key={h}>{h}</th>)}</tr></thead>
        <tbody>{campaigns.map(r=><tr key={r.id}>
          <td>{r.name}</td><td>{r.quality ?? "—"} {r.quality != null && <progress max="100" value={r.quality}/>}</td>
          <td>{r.consistency ?? "—"}</td><td>{r.rated}/{r.posts}</td><td>{r.approved}/{r.posts}</td><td>{r.requests}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <small>Newest first. Scores are AI estimates out of 100. A dash means no score was available.</small>
  </details>;
}
