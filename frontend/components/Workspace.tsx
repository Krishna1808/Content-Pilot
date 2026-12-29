import { Overview } from "./Insights";
import Image from "next/image";
import { History } from "lucide-react";
import { Palette } from "lucide-react";
import { useState, useEffect, useRef, type ReactNode } from "react";
import {
  Navigation,
  LayoutGrid,
  Sparkles,
  Compass,
  CalendarDays,
  Images,
  Activity,
  Receipt,
  PanelLeft,
  Moon,
  Sun,
  ArrowUpRight,
  ArrowRight,
  Plus,
  Video,
  Layers,
} from "lucide-react";
import type { AgentState } from "../services/types";
import { getAssetUrl } from "../services/api";

export const emptyState: AgentState = {
  business_details: {
    name: "",
    category: "",
    location: "",
    usp: "",
    goal: "",
    tone: "",
  },
  config: {},
  trend_research: null,
  source_pack: null,
  business_analysis: null,
  strategy: null,
  content_plan: null,
  posts: null,
  reels: null,
  review_report: null,
  current_agent: "None",
  next_agent: "",
  errors: [],
  spend_log: [],
  execution_logs: [],
};
const tabs = [
  ["dashboard", "Overview", LayoutGrid],
  ["brands", "Brand Kit", Palette],
  ["history", "Campaign history", History],
  ["generate", "Campaign builder", Sparkles],
  ["strategy", "Strategy", Compass],
  ["calendar", "Content calendar", CalendarDays],
  ["posts", "Media library", Images],
  ["allmedia", "All campaigns’ media", Layers],
  ["workflow", "AI activity", Activity],
  ["spend", "Costs & exports", Receipt],
] as const;
export const templates = [
  {
    label: "Product launch",
    title: "Fresh drop",
    text: "Introduce our newest product. Build anticipation with a teaser, reveal the key benefits and invite customers to try it.",
  },
  {
    label: "Seasonal promotion",
    title: "Summer sale",
    text: "Promote a limited-time summer offer. Highlight the featured collection and invite shoppers to visit this weekend.",
  },
  {
    label: "Brand awareness",
    title: "Our story",
    text: "Show what makes our business different. Introduce the people behind our work and take our audience behind the scenes.",
  },
];
type Props = { state: AgentState; go: (id: string) => void; running: boolean };
export function Workspace({
  brandName,
  tab,
  go,
  online,
  children,
}: Props & {
  brandName?: string;
  tab: string;
  online: boolean;
  children: ReactNode;
}) {
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    main.current?.scrollTo(0, 0);
  }, [tab]);
  const [toggle, setToggle] = useState(false);
  useEffect(() => {
    const mq = matchMedia("(max-width: 760px)");
    const reset = () => setToggle(false);
    mq.addEventListener("change", reset);
    return () => mq.removeEventListener("change", reset);
  }, []);
  const [dark, setDark] = useState(() =>
    typeof window !== "undefined" && localStorage.getItem("pilot-theme") === "dark");
  return (
    <div
      className={"pilot " + (dark ? "night " : "") + (toggle ? "toggle" : "")}
      onKeyDown={(e) => {
        if (e.key === "Escape") setToggle(false);
      }}
    >
      {toggle && (
        <button
          className="shade"
          aria-label="Close menu"
          onClick={() => setToggle(false)}
        />
      )}
      <aside>
        <strong className="logo">
          <Navigation fill="white" />
          <span>Content Pilot</span>
        </strong>
        <nav>
          {tabs.map(([id, name, Icon], i) => (
            <div key={id}>
              {[0, 7].includes(i) && (
                <small>{i ? "Monitoring" : "Workspace"}</small>
              )}
              <button
                title={name}
                aria-label={name}
                aria-current={tab === id ? "page" : undefined}
                onClick={() => {
                  go(id);
                  if (matchMedia("(max-width: 760px)").matches)
                    setToggle(false);
                }}
              >
                <Icon />
                <span>{name}</span>
              </button>
            </div>
          ))}
        </nav>
        <footer>
          <b>{brandName?.charAt(0) || "P"}</b>
          <div>
            {brandName || "Personal workspace"}
            <p>{online ? "Connected" : "Local drafts"}</p>
          </div>
        </footer>
      </aside>
      <main ref={main}>
        <header>
          <button
            aria-label="Toggle sidebar"
            onClick={() => setToggle(!toggle)}
          >
            <PanelLeft />
          </button>
          <span>{tabs.find((t) => t[0] === tab)?.[1]}</span>
          <button
            aria-label="Switch theme"
            onClick={() => {
              localStorage.setItem("pilot-theme", dark ? "light" : "dark");
              setDark(!dark);
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
          <button className="primary" onClick={() => go("generate")}>
            <Plus />
            Campaign
          </button>
        </header>
        <article>{children}</article>
      </main>
    </div>
  );
}
export function Home({
  draftKey,
  state: s,
  running,
  go,
  cost,
}: Props & { draftKey: string; cost: number }) {
  const ready = !!s.review_report?.ready_for_export;
  const flagged = s.review_report?.status === "failed";
  const pending = !!s.review_report && !ready && !flagged;
  const review = !!s.strategy && !ready;
  const stats = [
    { icon: Images, name: "Posts", value: s.posts?.length || 0, to: "posts" },
    { icon: Video, name: "Reels", value: s.reels?.length || 0, to: "posts" },
    {
      icon: Layers,
      name: "Completed steps",
      value: new Set(
        s.execution_logs
          .filter((l) => l.status === "success")
          .map((l) => l.agent),
      ).size,
      to: "workflow",
    },
    {
      icon: Receipt,
      name: s.api_usage ? "API calls" : "Recorded cost",
      value: s.api_usage ? Object.values(s.api_usage).reduce((n, row) => n + row.requests, 0) : cost > 0 ? "₹" + cost.toFixed(2) : "Unreported",
      to: "spend",
    },
  ];
  return (
    <div className="home">
      <div className="flight">
        <strong>
          <Sparkles size={16} /> Campaign studio
        </strong>
        <h1>
          {running
            ? "Creating your campaign"
            : flagged
              ? "Your draft needs review"
              : ready
                ? "Your campaign is ready"
                : pending ? "Review your posts"
                : review
                  ? "Review your strategy"
                  : "What will you create today?"}
        </h1>
        <p>
          {running
            ? s.current_agent
            : review || ready
              ? s.business_details.goal
              : "Turn a brief into a week of posts and reels."}
        </p>
        <button
          onClick={() =>
            go(
              running
                ? "workflow"
                : flagged
                  ? "spend"
                  : ready || pending
                    ? "posts"
                    : review
                      ? "strategy"
                      : "generate",
            )
          }
        >
          {running
            ? "View activity"
            : flagged
              ? "View review flags"
              : ready || pending
                ? "Review media"
                : review
                  ? "Open strategy"
                  : "Create campaign"}
          <ArrowRight />
        </button>
      </div>
      <h2>Campaign overview</h2>
      <div className="stats">
        {stats.map(({ icon: Icon, name, value, to }) => (
          <button key={name} onClick={() => go(to)}>
            <Icon />
            <div>
              {name}
              <b>{value}</b>
            </div>
          </button>
        ))}
      </div>
      <Overview state={s} />
      {s.posts?.length ? (
        <>
          <h2>Latest creatives</h2>
          <div className="tiles">
            {s.posts.slice(0, 3).map((post) => (
              <button key={post.day} onClick={() => go("posts")}>
                <Image unoptimized width={1080} height={1350}
                  alt={post.caption}
                  src={getAssetUrl(post.image_file_path)}
                />
              </button>
            ))}
          </div>
        </>
      ) : (
        !running &&
        !review &&
        !ready && (
          <>
            <h2>Start from a template</h2>
            <div className="tiles">
              {templates.map((t) => (
                <button
                  key={t.title}
                  onClick={() => {
                    if (
                      sessionStorage.getItem(draftKey) &&
                      !confirm("Replace the current brief with this template?")
                    )
                      return;
                    sessionStorage.setItem(
                      draftKey,
                      JSON.stringify({ campaignName: t.title, prompt: t.text }),
                    );
                    go("generate");
                  }}
                >
                  <b>{t.title}</b>
                  <span>
                    {t.label}
                    <ArrowUpRight />
                  </span>
                </button>
              ))}
            </div>
          </>
        )
      )}
    </div>
  );
}
