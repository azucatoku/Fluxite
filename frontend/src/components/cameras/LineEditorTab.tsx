import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Canvas, Circle, FabricImage, Line as FabricLine, FabricText } from "fabric";
import { Camera as CameraIcon, Loader2, RefreshCw, Save, Trash2 } from "lucide-react";
import { v2 } from "@/api/v2";
import { Brackets } from "@/components/layout/primitives";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import type { CameraDetail, LinePayload, PersonCountMode } from "@/types";
import { LINE } from "./lineColors";

type Kind = "person" | "vehicle";
type Mode = "select" | "add-person" | "add-vehicle";

type EditableLine = {
  uid: string;
  kind: Kind;
  label: string;
  x1: number; y1: number; x2: number; y2: number;
};

const PERSON_LABELS = ["near", "mid", "far"] as const;
const DIRECTIONAL_LABELS = ["in", "out"] as const;

const PERSON_LINE = LINE.person;
const VEHICLE_LINE = LINE.vehicle;
const CANVAS_BG = LINE.canvasBg;
const LABEL_TEXT = LINE.labelText;
const HANDLE_FILL = LINE.handleFill;

function uid() { return Math.random().toString(36).slice(2, 9); }

function payloadsToLines(payloads: LinePayload[], kind: Kind): EditableLine[] {
  return payloads.map((p) => ({
    uid: uid(),
    kind,
    label: p.label,
    x1: p.points[0]?.[0] ?? 0, y1: p.points[0]?.[1] ?? 0,
    x2: p.points[1]?.[0] ?? 0, y2: p.points[1]?.[1] ?? 0,
  }));
}

function linesToPayloads(lines: EditableLine[]): LinePayload[] {
  return lines.map((ln) => ({
    label: ln.label,
    points: [[Math.round(ln.x1), Math.round(ln.y1)], [Math.round(ln.x2), Math.round(ln.y2)]],
  }));
}

type Props = { camera: CameraDetail };

/** 선 그리기 — Fabric 캔버스(freeze 스냅샷 위 선) + 디자인 컨트롤 패널. (Claude Design) */
export function LineEditorTab({ camera }: Props) {
  const qc = useQueryClient();
  const { isAdmin } = useAuth();
  const toast = useToast();
  const canvasElRef = useRef<HTMLCanvasElement>(null);
  const fabricRef = useRef<Canvas | null>(null);
  const imageRef = useRef<FabricImage | null>(null);

  const [snapshotKey, setSnapshotKey] = useState(() => Date.now());
  const [snapshotError, setSnapshotError] = useState<string | null>(null);
  const [naturalSize, setNaturalSize] = useState({ w: 1920, h: 1080 });
  // 캔버스 열 실제 폭(ResizeObserver) — 고정 픽셀 캔버스를 이 폭에 맞춰 줄여 오른쪽 오버플로 방지
  const canvasColRef = useRef<HTMLDivElement>(null);
  const [colWidth, setColWidth] = useState(960);
  const displaySize = useMemo(() => {
    const w = Math.max(120, Math.min(naturalSize.w, 960, colWidth - 4));
    return { w, h: (naturalSize.h * w) / naturalSize.w };
  }, [naturalSize, colWidth]);
  const [mode, setMode] = useState<Mode>("select");
  const [pending, setPending] = useState<{ x: number; y: number } | null>(null);
  const [lines, setLines] = useState<EditableLine[]>(() => [
    ...payloadsToLines(camera.person_lines, "person"),
    ...payloadsToLines(camera.vehicle_lines, "vehicle"),
  ]);
  const [activeUid, setActiveUid] = useState<string | null>(null);
  const [personMode, setPersonMode] = useState<PersonCountMode>(camera.person_count_mode ?? "triple");

  const linesRef = useRef(lines);
  linesRef.current = lines;
  const modeRef = useRef<Mode>(mode);
  const pendingRef = useRef<{ x: number; y: number } | null>(pending);
  const personModeRef = useRef<PersonCountMode>(personMode);
  const scaleRef = useRef(1);
  useEffect(() => { modeRef.current = mode; }, [mode]);
  useEffect(() => { pendingRef.current = pending; }, [pending]);
  useEffect(() => { personModeRef.current = personMode; }, [personMode]);

  useEffect(() => {
    setLines([
      ...payloadsToLines(camera.person_lines, "person"),
      ...payloadsToLines(camera.vehicle_lines, "vehicle"),
    ]);
    setActiveUid(null);
    setPending(null);
    setPersonMode(camera.person_count_mode ?? "triple");
    setSnapshotKey(Date.now());
  }, [camera.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const scale = useMemo(() => displaySize.w / naturalSize.w, [displaySize.w, naturalSize.w]);
  useEffect(() => { scaleRef.current = scale; }, [scale]);
  const toCanvas = (x: number, y: number) => ({ x: x * scale, y: y * scale });

  const snapshotUrl = useMemo(() => {
    const base = camera.source.replace(/\/stream$/, "/snapshot.jpg");
    return `${base}?t=${snapshotKey}`;
  }, [camera.source, snapshotKey]);

  // ── Fabric 캔버스 1회 초기화 ───────────────────────────────────────────
  useEffect(() => {
    if (!canvasElRef.current) return;
    const c = new Canvas(canvasElRef.current, {
      selection: false,
      backgroundColor: CANVAS_BG,
      width: displaySize.w,
      height: displaySize.h,
    });
    fabricRef.current = c;

    c.on("mouse:down", (opt) => {
      if (!fabricRef.current) return;
      const target = opt.target;
      const tData = (target as unknown as { data?: { handleOf?: string; lineUid?: string } } | null)?.data;
      if (tData?.handleOf) return;
      if (tData?.lineUid && tData.lineUid !== "__pending__") {
        if (pendingRef.current) setPending(null);
        setActiveUid(tData.lineUid);
        return;
      }

      const currentMode = modeRef.current;
      if (currentMode === "select") return;

      const p = c.getViewportPoint(opt.e);
      const sc = scaleRef.current || 1;
      const img = { x: p.x / sc, y: p.y / sc };

      const currentPending = pendingRef.current;
      if (!currentPending) {
        setPending({ x: img.x, y: img.y });
        return;
      }

      const kind: Kind = currentMode === "add-person" ? "person" : "vehicle";
      const pMode = personModeRef.current;
      const personCount = linesRef.current.filter((l) => l.kind === "person").length;
      const maxPerson = pMode === "tripwire" ? 1 : pMode === "directional" ? 2 : 3;
      if (kind === "person" && personCount >= maxPerson) {
        setPending(null);
        setMode("select");
        return;
      }
      const presetLabel =
        kind === "person"
          ? (pMode === "tripwire"
              ? "io"
              : pMode === "directional"
                ? (DIRECTIONAL_LABELS.find((lbl) => !linesRef.current.some((l) => l.kind === "person" && l.label === lbl)) ?? "in")
                : PERSON_LABELS.find((lbl) => !linesRef.current.some((l) => l.kind === "person" && l.label === lbl)) ?? "near")
          : nextVehicleLabel(linesRef.current);
      const newLine: EditableLine = {
        uid: uid(),
        kind,
        label: presetLabel,
        x1: currentPending.x, y1: currentPending.y, x2: img.x, y2: img.y,
      };
      setLines((prev) => [...prev, newLine]);
      setActiveUid(newLine.uid);
      setPending(null);
      setMode("select");
    });

    return () => {
      c.dispose();
      fabricRef.current = null;
      imageRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const c = fabricRef.current;
    if (!c) return;
    c.setDimensions({ width: displaySize.w, height: displaySize.h });
    const img = imageRef.current;
    if (img) {
      const s = displaySize.w / naturalSize.w;
      img.scaleX = s;
      img.scaleY = s;
      img.set({ left: 0, top: 0 });
    }
    c.requestRenderAll();
  }, [displaySize.w, displaySize.h, naturalSize.w, naturalSize.h]);

  // 캔버스 열 폭 추적 → colWidth (displaySize 가 이에 맞춰 축소). 창/비율 변하면 캔버스도 fit.
  useEffect(() => {
    const el = canvasColRef.current;
    if (!el) return;
    const measure = () => setColWidth(Math.max(120, Math.floor(el.clientWidth)));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // ── snapshot 로드 → 배경 이미지 + naturalSize 계산 ────────────────────
  useEffect(() => {
    const c = fabricRef.current;
    if (!c) return;
    let cancelled = false;
    setSnapshotError(null);
    FabricImage.fromURL(snapshotUrl).then((img) => {
      if (cancelled || !fabricRef.current) return;
      const naturalW = img.width ?? 1920;
      const naturalH = img.height ?? 1080;
      setNaturalSize({ w: naturalW, h: naturalH });

      // 초기 스케일(플래시 방지) — 정확값은 size 동기화 effect 가 displaySize 로 보정
      const s0 = Math.max(120, Math.min(naturalW, 960, colWidth - 4)) / naturalW;
      img.set({ left: 0, top: 0, selectable: false, evented: false });
      img.scaleX = s0;
      img.scaleY = s0;

      if (imageRef.current) c.remove(imageRef.current);
      imageRef.current = img;
      c.add(img);
      c.sendObjectToBack(img);
      c.requestRenderAll();
    }).catch((e) => {
      if (cancelled) return;
      setSnapshotError(
        `snapshot 로드 실패 — 엣지 스트리머가 켜져 있고 ${snapshotUrl} 가 응답하는지 확인하세요. (${e instanceof Error ? e.message : String(e)})`,
      );
    });
    return () => { cancelled = true; };
  }, [snapshotUrl]);

  // ── lines 상태 → 캔버스 객체 동기화 ───────────────────────────────────
  useEffect(() => {
    const c = fabricRef.current;
    if (!c) return;
    const toRemove = c.getObjects().filter((o) => {
      const data = (o as { data?: Record<string, unknown> }).data;
      return data && ("lineUid" in data || "handleOf" in data);
    });
    toRemove.forEach((o) => c.remove(o));

    for (const ln of lines) {
      const color = ln.kind === "person" ? PERSON_LINE : VEHICLE_LINE;
      const p1 = toCanvas(ln.x1, ln.y1);
      const p2 = toCanvas(ln.x2, ln.y2);
      const active = activeUid === ln.uid;
      const fab = new FabricLine([p1.x, p1.y, p2.x, p2.y], {
        stroke: color,
        strokeWidth: active ? 4 : 3,
        selectable: false,
        evented: true,
        hoverCursor: "pointer",
      });
      (fab as unknown as { data: Record<string, unknown> }).data = { lineUid: ln.uid };
      c.add(fab);

      const labelText = new FabricText(ln.label, {
        left: (p1.x + p2.x) / 2,
        top: (p1.y + p2.y) / 2,
        fontSize: 12,
        fontWeight: 600,
        fontFamily: "IBM Plex Mono, monospace",
        fill: LABEL_TEXT,
        backgroundColor: color,
        padding: 3,
        originX: "center",
        originY: "center",
        selectable: false,
        evented: false,
      });
      (labelText as unknown as { data: Record<string, unknown> }).data = { lineUid: ln.uid };
      c.add(labelText);

      [{ end: "p1", x: p1.x, y: p1.y }, { end: "p2", x: p2.x, y: p2.y }].forEach((h) => {
        const handle = new Circle({
          left: h.x, top: h.y,
          radius: 6, fill: HANDLE_FILL, stroke: color, strokeWidth: 2.5,
          originX: "center", originY: "center",
          hasBorders: false, hasControls: false,
          hoverCursor: "move",
        });
        (handle as unknown as { data: Record<string, unknown> }).data = { handleOf: ln.uid, end: h.end };
        c.add(handle);
      });
    }
    if (pending) {
      const p = toCanvas(pending.x, pending.y);
      const dot = new Circle({
        left: p.x, top: p.y, radius: 5, fill: PERSON_LINE, originX: "center", originY: "center",
        selectable: false, evented: false,
      });
      (dot as unknown as { data: Record<string, unknown> }).data = { lineUid: "__pending__" };
      c.add(dot);
    }
    c.requestRenderAll();
  }, [lines, activeUid, pending, scale]); // eslint-disable-line react-hooks/exhaustive-deps

  // ── 끝점 드래그 ────────────────────────────────────────────────────────
  useEffect(() => {
    const c = fabricRef.current;
    if (!c) return;

    type HandleTarget = { data?: { handleOf?: string; end?: string }; left?: number; top?: number };

    const findLineFor = (uid: string) =>
      c.getObjects().find((o) => {
        const d = (o as unknown as { data?: { lineUid?: string } }).data;
        return d?.lineUid === uid && (o as { type?: string }).type === "line";
      }) as (FabricLine & { set: (p: Record<string, unknown>) => void }) | undefined;

    const onMoving = (opt: { target?: object }) => {
      const t = opt.target as HandleTarget | undefined;
      if (!t?.data?.handleOf || !t.data.end) return;
      const fab = findLineFor(t.data.handleOf);
      if (!fab) return;
      const props = t.data.end === "p1" ? { x1: t.left ?? 0, y1: t.top ?? 0 } : { x2: t.left ?? 0, y2: t.top ?? 0 };
      fab.set(props);
      c.requestRenderAll();
    };

    const onModified = (opt: { target?: object }) => {
      const t = opt.target as HandleTarget | undefined;
      if (!t?.data?.handleOf || !t.data.end) return;
      const sc = scaleRef.current || 1;
      const img = { x: (t.left ?? 0) / sc, y: (t.top ?? 0) / sc };
      setLines((prev) => prev.map((ln) => {
        if (ln.uid !== t.data!.handleOf) return ln;
        if (t.data!.end === "p1") return { ...ln, x1: img.x, y1: img.y };
        return { ...ln, x2: img.x, y2: img.y };
      }));
    };

    c.on("object:moving", onMoving);
    c.on("object:modified", onModified);
    return () => {
      c.off("object:moving", onMoving);
      c.off("object:modified", onModified);
    };
  }, []);

  // ── 검증 ──────────────────────────────────────────────────────────────
  const personLines = lines.filter((l) => l.kind === "person");
  const vehicleLines = lines.filter((l) => l.kind === "vehicle");
  const personLabels = personLines.map((l) => l.label);
  const personLabelsValid =
    personMode === "tripwire"
      ? personLines.length === 1
      : personMode === "directional"
        ? personLines.length === 2 && new Set(personLabels).size === 2 &&
          personLabels.every((l) => (DIRECTIONAL_LABELS as readonly string[]).includes(l))
        : personLines.length === 3 && new Set(personLabels).size === 3 &&
          personLabels.every((l) => (PERSON_LABELS as readonly string[]).includes(l));
  const vehicleLabelsUnique = new Set(vehicleLines.map((l) => l.label)).size === vehicleLines.length;
  const canSave = personLabelsValid && vehicleLabelsUnique;
  const maxPerson = personMode === "tripwire" ? 1 : personMode === "directional" ? 2 : 3;

  const save = useMutation({
    mutationFn: () =>
      v2.updateCamera(camera.id, {
        person_lines: linesToPayloads(personLines),
        vehicle_lines: linesToPayloads(vehicleLines),
        person_count_mode: personMode,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cameras-full"] });
      toast.success("저장되었습니다");
    },
    onError: (e) => toast.error((e as Error).message.split("\n")[0]),
  });

  const switchPersonMode = (m: PersonCountMode) => {
    if (m === personMode) return;
    setPersonMode(m);
    setActiveUid(null);
    setPending(null);
    setLines((prev) => {
      const persons = prev.filter((l) => l.kind === "person");
      const others = prev.filter((l) => l.kind !== "person");
      if (m === "tripwire") {
        const first = persons[0];
        return first ? [...others, { ...first, label: "io" }] : others;
      }
      if (m === "directional") {
        const far = persons.find((l) => l.label === "far");
        const near = persons.find((l) => l.label === "near");
        if (far && near) return [...others, { ...far, label: "in" }, { ...near, label: "out" }];
        const two = persons.slice(0, 2);
        return [...others, ...two.map((l, i) => ({ ...l, label: i === 0 ? "in" : "out" }))];
      }
      if (persons.length > 0 && persons.every((l) => ["io", "in", "out"].includes(l.label))) return others;
      return prev;
    });
  };

  const active = lines.find((l) => l.uid === activeUid) ?? null;

  const modeHint =
    personMode === "tripwire"
      ? "선 1개 — 그린 방향 기준 유입/유출(반대면 선을 반대로). 군중·저fps에 견고."
      : personMode === "directional"
        ? "선 2개 — in선(보통 far/위)은 유입만, out선(보통 near/아래)은 유출만 전담. 방향은 세로 이동으로 판정."
        : "near/mid/far 3선을 순서대로 통과해야 집계. 한산한 장면용.";

  const personLineLabel =
    personMode === "tripwire" ? "보행자 선 (트립와이어)"
      : personMode === "directional" ? "보행자 선 (in 유입 · out 유출)"
        : "보행자 선 (near/mid/far)";

  return (
    <div className="split-260" style={{ alignItems: "start" }}>
      {/* ── 컨트롤 패널 ── */}
      <div className="col" style={{ gap: 18 }}>
        <div>
          <div className="metaline" style={{ marginBottom: 8 }}>보행자 카운팅 방식</div>
          <div className="seg" style={{ flexWrap: "wrap" }}>
            <button className={personMode === "triple" ? "on" : ""} disabled={!isAdmin} onClick={() => switchPersonMode("triple")}>3선 순차</button>
            <button className={personMode === "tripwire" ? "on" : ""} disabled={!isAdmin} onClick={() => switchPersonMode("tripwire")}>트립와이어</button>
            <button className={personMode === "directional" ? "on" : ""} disabled={!isAdmin} onClick={() => switchPersonMode("directional")}>방향 분리</button>
          </div>
          <div className="slider-hint" style={{ marginTop: 8 }}>{modeHint}</div>
        </div>

        <div>
          <div className="metaline" style={{ marginBottom: 8 }}>도구</div>
          <div className="row" style={{ gap: 8 }}>
            <button className={`btn sm ${mode === "select" ? "primary" : "ghost"}`} onClick={() => setMode("select")}>선택</button>
            <button className={`btn sm ${mode === "add-person" ? "primary" : "ghost"}`} onClick={() => setMode("add-person")}>+보행자</button>
            <button className={`btn sm ${mode === "add-vehicle" ? "primary" : "ghost"}`} onClick={() => setMode("add-vehicle")}>+차량</button>
          </div>
          {mode !== "select" && (
            <div className="slider-hint" style={{ marginTop: 8 }}>
              캔버스를 두 번 클릭하면 선이 생깁니다 {pending && "(1점 찍음)"}.
            </div>
          )}
        </div>

        <div>
          <div className="metaline" style={{ marginBottom: 6 }}>활성 선</div>
          {active ? (
            <ActiveLineEditor
              line={active}
              allLines={lines}
              personMode={personMode}
              onLabelChange={(label) => setLines((prev) => prev.map((l) => (l.uid === active.uid ? { ...l, label } : l)))}
              onDelete={() => {
                setLines((prev) => prev.filter((l) => l.uid !== active.uid));
                setActiveUid(null);
              }}
            />
          ) : (
            <div className="slider-hint" style={{ marginBottom: 12 }}>캔버스의 선을 클릭하면 라벨 편집·삭제 가능.</div>
          )}

          <div className="spread" style={{ padding: "10px 0", borderTop: "1px solid var(--border)" }}>
            <span className="sec" style={{ fontSize: 13 }}>{personLineLabel}</span>
            <span className="pill-tab" style={{ color: personLabelsValid ? PERSON_LINE : "var(--critical)", borderColor: personLabelsValid ? "rgba(47,230,160,.3)" : "rgba(255,77,94,.35)" }}>
              {personLines.length}/{maxPerson}
            </span>
          </div>
          {!personLabelsValid && personLines.length > 0 && (
            <div className="metaline" style={{ color: "var(--critical)", marginTop: 4 }}>
              {personMode === "tripwire"
                ? `트립와이어는 선 1개만 (현재 ${personLines.length}개)`
                : personMode === "directional"
                  ? `'in'·'out' 라벨 각 1개 (현재: ${personLabels.join(", ") || "없음"})`
                  : `near/mid/far 각 1개 (현재: ${personLabels.join(", ") || "없음"})`}
            </div>
          )}
          <div className="spread" style={{ padding: "10px 0", borderTop: "1px solid var(--border)" }}>
            <span className="sec" style={{ fontSize: 13 }}>차량 선 (a/b/c…)</span>
            <span className="pill-tab" style={{ color: vehicleLabelsUnique ? VEHICLE_LINE : "var(--critical)", borderColor: vehicleLabelsUnique ? "rgba(245,165,36,.3)" : "rgba(255,77,94,.35)" }}>
              {vehicleLines.length}
            </span>
          </div>
          {!vehicleLabelsUnique && (
            <div className="metaline" style={{ color: "var(--critical)", marginTop: 4 }}>차량 선 라벨이 중복되었습니다.</div>
          )}
        </div>

        <button className="btn primary" style={{ width: "100%", justifyContent: "center" }} disabled={!canSave || save.isPending || !isAdmin} onClick={() => save.mutate()}>
          {save.isPending ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} 저장
        </button>
        {save.isError && (
          <div className="warnbox">
            <h3>저장 실패</h3>
            <p className="metaline" style={{ wordBreak: "break-all" }}>{(save.error as Error).message}</p>
          </div>
        )}
      </div>

      {/* ── 캔버스 ── */}
      <div ref={canvasColRef}>
        <div className="spread" style={{ marginBottom: 12 }}>
          <span className="metaline">
            원본 {naturalSize.w}×{naturalSize.h} · 표시 {Math.round(displaySize.w)}×{Math.round(displaySize.h)} (×{scale.toFixed(2)})
          </span>
          <button className="btn ghost sm" onClick={() => setSnapshotKey(Date.now())}>
            <RefreshCw size={14} /> 다시 찍기
          </button>
        </div>
        {snapshotError && (
          <div className="warnbox" style={{ marginBottom: 12 }}>
            <h3>배경 영상을 불러오지 못했습니다</h3>
            <p className="metaline" style={{ wordBreak: "break-all" }}>{snapshotError}</p>
          </div>
        )}
        <div className="viewport bracketed" style={{ position: "relative", display: "inline-block", lineHeight: 0 }}>
          <Brackets />
          <span className="vp-label" style={{ zIndex: 3 }}>FREEZE · {naturalSize.w}×{naturalSize.h} SNAPSHOT</span>
          <canvas ref={canvasElRef} />
        </div>
        <div className="metaline" style={{ marginTop: 10, display: "flex", alignItems: "center", gap: 6 }}>
          <CameraIcon size={13} /> snapshot 1장을 freeze 한 위에 그립니다. 영상이 바뀌면 "다시 찍기".
        </div>
      </div>
    </div>
  );
}

function ActiveLineEditor({
  line, allLines, personMode = "triple", onLabelChange, onDelete,
}: {
  line: EditableLine;
  allLines: EditableLine[];
  personMode?: PersonCountMode;
  onLabelChange: (label: string) => void;
  onDelete: () => void;
}) {
  const delBtn = (
    <button className="btn danger sm" style={{ width: "100%", justifyContent: "center" }} onClick={onDelete}>
      <Trash2 size={13} /> 이 선 삭제
    </button>
  );

  if (line.kind === "person") {
    if (personMode === "tripwire") {
      return (
        <div className="col" style={{ gap: 10, marginBottom: 12 }}>
          <div className="slider-hint">
            사람이 이 선을 <b className="sec">가로지르는 방향</b>으로 유입/유출 집계. 반대로 나오면 끝점을 끌어 선을 뒤집으세요.
          </div>
          {delBtn}
        </div>
      );
    }
    if (personMode === "directional") {
      return (
        <div className="col" style={{ gap: 10, marginBottom: 12 }}>
          <div className="seg">
            {DIRECTIONAL_LABELS.map((lbl) => {
              const taken = allLines.some((l) => l.kind === "person" && l.label === lbl && l.uid !== line.uid);
              return (
                <button key={lbl} className={line.label === lbl ? "on" : ""} disabled={taken && line.label !== lbl} onClick={() => onLabelChange(lbl)}>
                  {lbl === "in" ? "in 유입" : "out 유출"}
                </button>
              );
            })}
          </div>
          <div className="slider-hint"><b className="sec">in</b>=유입(far/위), <b className="sec">out</b>=유출(near/아래). 방향은 세로 이동으로 판정.</div>
          {delBtn}
        </div>
      );
    }
    return (
      <div className="col" style={{ gap: 10, marginBottom: 12 }}>
        <div className="seg">
          {PERSON_LABELS.map((lbl) => {
            const taken = allLines.some((l) => l.kind === "person" && l.label === lbl && l.uid !== line.uid);
            return (
              <button key={lbl} className={line.label === lbl ? "on" : ""} disabled={taken && line.label !== lbl} onClick={() => onLabelChange(lbl)}>
                {lbl}
              </button>
            );
          })}
        </div>
        {delBtn}
      </div>
    );
  }
  return (
    <div className="col" style={{ gap: 10, marginBottom: 12 }}>
      <input className="input mono" value={line.label} onChange={(e) => onLabelChange(e.target.value)} placeholder="차량 라벨 (a/b/c…)" />
      {delBtn}
    </div>
  );
}

function nextVehicleLabel(lines: EditableLine[]): string {
  const used = new Set(lines.filter((l) => l.kind === "vehicle").map((l) => l.label));
  for (let i = 0; i < 26; i++) {
    const c = String.fromCharCode(97 + i);
    if (!used.has(c)) return c;
  }
  return "x";
}
