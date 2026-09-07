import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { Splitter, type SplitterRef } from "antd";

const sections = ["川普 truth", "美股新闻", "semi-analysis", "serenity", "btc-盯盘日报", "昨夜美股", "美股大事历", "投行研报信号", "polymarket"];
const sectionIcons: Record<string, string> = { "川普 truth": "🗣️", "美股新闻": "📰", "semi-analysis": "🔬", serenity: "📡", "btc-盯盘日报": "₿", "昨夜美股": "🌙", "美股大事历": "📅", "投行研报信号": "🏦", polymarket: "📊" };
const marketSections = new Set(["川普 truth", "美股新闻", "serenity", "btc-盯盘日报", "昨夜美股", "美股大事历", "polymarket"]);

type DeskItem = { title: string; summary: string; published_at?: string; url?: string; source?: string; kind?: "regular" | "subscription" | "repost" };
type DeskResponse = { section: string; items: DeskItem[]; diagnostic?: { code: string; message: string } | null };

function truthPostParts(item: DeskItem) {
  const match = item.summary.match(/\s*原文\s*[:：]\s*/i);
  if (!match || match.index === undefined) return { body: item.summary, original: "" };
  return { body: item.summary.slice(0, match.index).trim(), original: item.summary.slice(match.index + match[0].length).trim() };
}

function displayPostTime(value?: string) {
  if (!value) return "时间未提供";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false });
}

export function InformationDeskPage({ symbol }: { symbol: string | null }) {
  const [section, setSection] = useState(sections[0]);
  const [result, setResult] = useState<DeskResponse>({ section, items: [] });
  const [loading, setLoading] = useState(false);
  const [serenitySplit, setSerenitySplit] = useState(50);
  const [truthSplit, setTruthSplit] = useState(50);
  const [serenityRightCollapsed, setSerenityRightCollapsed] = useState(false);
  const [truthRightCollapsed, setTruthRightCollapsed] = useState(false);
  const [serenitySqueezing, setSerenitySqueezing] = useState(false);
  const [truthSqueezing, setTruthSqueezing] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [serenityExpandY, setSerenityExpandY] = useState(0);
  const [truthExpandY, setTruthExpandY] = useState(0);
  const splitRef = useRef<SplitterRef>(null);
  const expandDragRef = useRef({ active: false, moved: false, startY: 0, startOffset: 0 });

  useEffect(() => {
    document.body.classList.add("information-route");
    return () => document.body.classList.remove("information-route");
  }, []);

  useEffect(() => {
    setResult((previous) => previous.section === section ? previous : { section, items: [] });
  }, [section]);

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 30000);
    setLoading(true);
    fetch(`/api/information-desk?section=${encodeURIComponent(section)}&symbol=${encodeURIComponent(symbol ?? "")}`, { signal: controller.signal })
      .then((response) => response.json())
      .then((payload: DeskResponse) => { if (!cancelled) setResult(payload); })
      .catch(() => { if (!cancelled) setResult((previous) => ({ ...previous, section, diagnostic: { code: "network_error", message: "信息源响应超时或不可用，请确认后端与 Vibe-Trading MCP 已启动。" } })); })
      .finally(() => { window.clearTimeout(timeout); if (!cancelled) setLoading(false); });
    return () => { cancelled = true; window.clearTimeout(timeout); controller.abort(); };
  }, [section, symbol]);

  const renderItem = (item: DeskItem, index: number) => {
    const truth = section === "川普 truth" ? truthPostParts(item) : null;
    return <article className={`info-item${truth ? " truth-post" : ""}`} key={`${item.url ?? item.title}-${index}`}>
      {truth ? <>
        <div className="truth-post-time">北京时间 {displayPostTime(item.published_at)}</div>
        <div className="truth-post-source">{item.title}</div>
        <p>{truth.body}</p>
        {truth.original && <p className="truth-post-original"><strong>原文：</strong>{truth.original}</p>}
      </> : <>
        <div className="info-item-meta"><span>{item.source ?? "信息源"}</span>{item.published_at && <time>{item.published_at}</time>}</div>
        <h3>{item.title}</h3><p>{item.summary}</p>
      </>}
      {item.url && <a href={item.url} target="_blank" rel="noreferrer">查看原文 ↗</a>}
    </article>;
  };
  const serenityItems = section === "serenity" ? result.items : [];
  const regularItems = serenityItems.filter((item) => item.kind !== "subscription");
  const subscriptionItems = serenityItems.filter((item) => item.kind === "subscription");
  const truthItems = section === "川普 truth" ? result.items : [];
  const truthPosts = truthItems.filter((item) => item.kind !== "repost");
  const truthReposts = truthItems.filter((item) => item.kind === "repost");
  const activeRightSplit = section === "serenity" ? 100 - serenitySplit : 100 - truthSplit;
  const squeezeOpacity = activeRightSplit < 18 ? Math.max(0, activeRightSplit / 18) : undefined;
  const lastSplitRef = useRef(50);
  const resizeDirectionRef = useRef<"left" | "right" | null>(null);
  const handleSplitterResize = (sizes: number[]) => {
    const rect = splitRef.current?.nativeElement.getBoundingClientRect();
    if (!rect || !sizes[0]) return;
    const value = Math.max(0, Math.min(100, (sizes[0] / rect.width) * 100));
    resizeDirectionRef.current = value < lastSplitRef.current ? "left" : value > lastSplitRef.current ? "right" : resizeDirectionRef.current;
    lastSplitRef.current = value;
    if (section === "serenity") setSerenitySplit(value); else setTruthSplit(value);
    if (section === "serenity") setSerenitySqueezing(value >= 82); else setTruthSqueezing(value >= 82);
  };
  const handleSplitterResizeEnd = () => {
    const collapseSetter = section === "serenity" ? setSerenityRightCollapsed : setTruthRightCollapsed;
    const splitSetter = section === "serenity" ? setSerenitySplit : setTruthSplit;
    if (resizeDirectionRef.current === "right" && lastSplitRef.current >= 82) collapseSetter(true);
    if (resizeDirectionRef.current === "left") { splitSetter(Math.min(72, lastSplitRef.current)); collapseSetter(false); }
    resizeDirectionRef.current = null;
    if (section === "serenity") setSerenitySqueezing(false); else setTruthSqueezing(false);
  };
  const restoreRightPane = (setter: (value: number) => void, collapseSetter: (value: boolean) => void) => {
    setter(50);
    collapseSetter(false);
  };
  const beginExpandDrag = (event: ReactPointerEvent<HTMLButtonElement>, setter: (value: number) => void, offset: number) => {
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    expandDragRef.current = { active: true, moved: false, startY: event.clientY, startOffset: offset };
  };
  const moveExpandDrag = (event: ReactPointerEvent<HTMLButtonElement>, setter: (value: number) => void) => {
    const drag = expandDragRef.current;
    if (!drag.active) return;
    const delta = event.clientY - drag.startY;
    if (Math.abs(delta) > 2) drag.moved = true;
    setter(Math.max(-240, Math.min(240, drag.startOffset + delta)));
  };
  const endExpandDrag = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (expandDragRef.current.active && event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
    expandDragRef.current.active = false;
  };

  return <main className={`page-shell info-desk${sidebarCollapsed ? " nav-collapsed" : ""}`}>
    <div className="info-layout">
      <aside aria-label="信息栏目">
        <button className="info-nav-toggle" type="button" onClick={() => setSidebarCollapsed((value) => !value)} aria-label={sidebarCollapsed ? "展开导航栏" : "收起导航栏"}><span>{sidebarCollapsed ? "›" : "‹"}</span><span className="info-nav-toggle-label">{sidebarCollapsed ? "展开" : "收起"}</span></button>
        {sections.map((item) => <button className={item === section ? "active" : ""} onClick={() => setSection(item)} key={item} title={sidebarCollapsed ? item : undefined} data-tooltip={sidebarCollapsed ? item : undefined}><span className="info-nav-icon" aria-hidden="true">{sectionIcons[item]}</span><span className="info-nav-label">{item}</span></button>)}
      </aside>
      <section className={`panel info-content${section === "serenity" || section === "川普 truth" ? " has-splitter" : ""}`}>
        <div className="info-content-heading"><div><span className="eyebrow">SOURCE FEED</span><h2>{section}</h2></div><span className="info-count">{loading ? <span className="info-loading"><i />加载中…</span> : `${result.items.length} 条`}</span></div>
        {loading && <div className="info-loading-panel"><span className="info-spinner" /><strong>正在获取最新信息</strong><small>最长等待 30 秒，请稍候</small></div>}
        {result.diagnostic && <div className="info-diagnostic">{result.diagnostic.message}</div>}
        {!loading && !result.diagnostic && result.items.length === 0 && <p className="info-empty">暂无可用信息</p>}
        {section === "serenity" || section === "川普 truth"
          ? (!loading && result.items.length > 0 ? <Splitter ref={splitRef} className={`serenity-columns${(section === "serenity" ? serenityRightCollapsed : truthRightCollapsed) ? " is-right-collapsed" : ""}`} onResize={handleSplitterResize} onResizeEnd={handleSplitterResizeEnd} lazy={false}>
            <Splitter.Panel size={`${section === "serenity" ? serenitySplit : truthSplit}%`} min="0%"><div className="serenity-pane"><h3>{section === "serenity" ? "普通帖子" : "发帖"}</h3>{(section === "serenity" ? regularItems : truthPosts).map(renderItem)}</div></Splitter.Panel>
            <Splitter.Panel size={`${(section === "serenity" ? serenityRightCollapsed : truthRightCollapsed) ? 0 : (section === "serenity" ? 100 - serenitySplit : 100 - truthSplit)}%`} min="0%"><div className={`serenity-pane${(section === "serenity" ? serenityRightCollapsed : truthRightCollapsed) ? " is-collapsed" : ""}${(section === "serenity" ? serenitySqueezing : truthSqueezing) ? " is-squeezing" : ""}`} style={squeezeOpacity === undefined ? undefined : { opacity: squeezeOpacity }}><h3>{section === "serenity" ? "订阅帖子" : "转发的帖子"}</h3>{(section === "serenity" ? subscriptionItems : truthReposts).map(renderItem)}</div></Splitter.Panel>
          </Splitter> : null)
          : result.items.map(renderItem)}
        {!loading && result.items.length > 0 && (section === "serenity" || section === "川普 truth") ? ((section === "serenity" ? serenityRightCollapsed : truthRightCollapsed) && <button className="serenity-expand" type="button" aria-label="恢复右侧栏" style={{ top: `calc(50% + ${section === "serenity" ? serenityExpandY : truthExpandY}px)` }} onPointerDown={(event) => beginExpandDrag(event, section === "serenity" ? setSerenityExpandY : setTruthExpandY, section === "serenity" ? serenityExpandY : truthExpandY)} onPointerMove={(event) => moveExpandDrag(event, section === "serenity" ? setSerenityExpandY : setTruthExpandY)} onPointerUp={endExpandDrag} onClick={() => { if (expandDragRef.current.moved) { expandDragRef.current.moved = false; return; } restoreRightPane(section === "serenity" ? setSerenitySplit : setTruthSplit, section === "serenity" ? setSerenityRightCollapsed : setTruthRightCollapsed); }}>&lt;&lt;</button>) : null}
        <p className="info-disclaimer">信息来自只读数据源，仅供研究参考，不构成投资建议。</p>
      </section>
    </div>
  </main>;
}
