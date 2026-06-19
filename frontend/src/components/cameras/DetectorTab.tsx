import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, RotateCcw, Save, Eye, EyeOff } from "lucide-react";
import { v2 } from "@/api/v2";
import { ParamSlider } from "@/components/layout/primitives";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import type { CameraDetail, ClassParams, ModelParams } from "@/types";

type Props = { camera: CameraDetail };

// YOLO 입력 크기 — 32 의 배수 권장.
const IMGSZ_PRESETS = [320, 416, 512, 640, 800, 960, 1280, 1600, 1920] as const;

/** detector 탭 — YOLO 임계값 슬라이더 + 모델/imgsz + 트래킹 프리뷰. (Claude Design) */
export function DetectorTab({ camera }: Props) {
  const qc = useQueryClient();
  const { isAdmin } = useAuth();
  const toast = useToast();

  const [person, setPerson] = useState<ClassParams>(camera.person_params);
  const [vehicle, setVehicle] = useState<ClassParams>(camera.vehicle_params);
  const [model, setModel] = useState<ModelParams>(camera.model_params);

  useEffect(() => {
    setPerson(camera.person_params);
    setVehicle(camera.vehicle_params);
    setModel(camera.model_params);
  }, [camera.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const dirty = useMemo(
    () =>
      JSON.stringify(person) !== JSON.stringify(camera.person_params) ||
      JSON.stringify(vehicle) !== JSON.stringify(camera.vehicle_params) ||
      JSON.stringify(model) !== JSON.stringify(camera.model_params),
    [person, vehicle, model, camera],
  );

  const aspectError =
    person.aspect_min > person.aspect_max
      ? "보행자 aspect_min 이 aspect_max 보다 큽니다"
      : vehicle.aspect_min > vehicle.aspect_max
        ? "차량 aspect_min 이 aspect_max 보다 큽니다"
        : null;

  const save = useMutation({
    mutationFn: () =>
      v2.updateCamera(camera.id, { person_params: person, vehicle_params: vehicle, model_params: model }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cameras-full"] });
      toast.success("저장되었습니다");
    },
  });

  const reset = () => {
    setPerson(camera.person_params);
    setVehicle(camera.vehicle_params);
    setModel(camera.model_params);
  };

  const [previewOn, setPreviewOn] = useState(false);

  return (
    <div>
      <p className="metaline" style={{ marginBottom: 16 }}>
        YOLO 추론 임계값과 모델 입력 크기. 변경 후 저장 → <code>cameras.json</code> 갱신. <b className="sec">vision runner (T3) 재시작</b> 시점에 반영됩니다.
      </p>

      {isAdmin && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="spread">
            <div>
              <div className="card-title" style={{ fontSize: 14 }}>트래킹 프리뷰</div>
              <div className="slider-hint" style={{ marginTop: 6, maxWidth: "62ch" }}>
                켜면 현재 슬라이더 값으로 검출 결과(박스)를 영상 위에 그려줍니다. GPU·네트워크 절약을 위해 기본은 꺼짐.
              </div>
            </div>
            <button className={`btn sm ${previewOn ? "primary" : "ghost"}`} onClick={() => setPreviewOn((v) => !v)}>
              {previewOn ? <EyeOff size={14} /> : <Eye size={14} />} {previewOn ? "끄기" : "켜기"}
            </button>
          </div>
          {previewOn && <DetectionPreview cameraId={camera.id} person={person} vehicle={vehicle} model={model} />}
        </div>
      )}

      <div className="grid g2">
        <ClassParamsCard title="보행자 (person)" value={person} onChange={setPerson} defaults={camera.person_params} />
        <ClassParamsCard title="차량 (vehicle)" value={vehicle} onChange={setVehicle} defaults={camera.vehicle_params} />
      </div>

      <div className="divider" />
      <div className="card-title" style={{ fontSize: 14, marginBottom: 14 }}>모델 / 입력 크기</div>
      <div className="grid g2" style={{ gap: 16 }}>
        <ModelField label="보행자 모델 파일" value={model.person_name} onChange={(v) => setModel({ ...model, person_name: v })} placeholder="yolo26n_fine-tuned.pt" />
        <ImgszField label="보행자 imgsz" value={model.person_imgsz} onChange={(v) => setModel({ ...model, person_imgsz: v })} />
        <ModelField label="차량 모델 파일" value={model.vehicle_name} onChange={(v) => setModel({ ...model, vehicle_name: v })} placeholder="yolo26n.pt" />
        <ImgszField label="차량 imgsz" value={model.vehicle_imgsz} onChange={(v) => setModel({ ...model, vehicle_imgsz: v })} />
      </div>
      <p className="metaline" style={{ marginTop: 10 }}>
        파일은 <code>models/</code> 폴더에 있어야 합니다. imgsz 는 32 의 배수 권장.
      </p>

      {aspectError && (
        <div className="warnbox" style={{ marginTop: 16 }}>
          <h3>저장 불가</h3>
          <p className="metaline">{aspectError}</p>
        </div>
      )}
      {save.isError && (
        <div className="warnbox" style={{ marginTop: 16 }}>
          <h3>저장 실패</h3>
          <p className="metaline" style={{ wordBreak: "break-all" }}>{(save.error as Error).message}</p>
        </div>
      )}

      <div className="row" style={{ marginTop: 18 }}>
        <button className="btn primary" onClick={() => save.mutate()} disabled={!dirty || !!aspectError || save.isPending || !isAdmin}>
          {save.isPending ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} 저장
        </button>
        <button className="btn ghost" onClick={reset} disabled={!dirty || save.isPending}>
          <RotateCcw size={15} /> 원래대로
        </button>
      </div>
    </div>
  );
}

function ClassParamsCard({
  title,
  value,
  onChange,
  defaults,
}: {
  title: string;
  value: ClassParams;
  onChange: (v: ClassParams) => void;
  defaults: ClassParams;
}) {
  return (
    <div className="card" style={{ background: "var(--bg)" }}>
      <div className="card-head">
        <div className="card-title" style={{ fontSize: 14 }}>{title}</div>
        <span className="metaline">기본 conf={defaults.conf} iou={defaults.iou} min_box={defaults.min_box}</span>
      </div>
      <ParamSlider label="conf — 객체 신뢰도 임계값" hint="낮을수록 더 많이 잡지만 false positive ↑" min={0.05} max={0.9} step={0.01} value={value.conf} onChange={(v) => onChange({ ...value, conf: v })} />
      <ParamSlider label="iou — NMS 중복 박스 제거 임계값" hint="높을수록 가까운 박스를 별개로 유지" min={0.1} max={0.9} step={0.05} value={value.iou} onChange={(v) => onChange({ ...value, iou: v })} />
      <ParamSlider label="min_box — 최소 박스 크기 (px)" hint="이보다 작은 검출은 버림" min={2} max={120} step={1} value={value.min_box} suffix="px" onChange={(v) => onChange({ ...value, min_box: Math.round(v) })} />
      <div className="grid g2" style={{ gap: 16 }}>
        <ParamSlider label="aspect_min" hint="너비/높이 비율 최소" min={0.05} max={1} step={0.05} value={value.aspect_min} onChange={(v) => onChange({ ...value, aspect_min: v })} />
        <ParamSlider label="aspect_max" hint="너비/높이 비율 최대" min={1} max={5} step={0.1} value={value.aspect_max} onChange={(v) => onChange({ ...value, aspect_max: v })} />
      </div>
    </div>
  );
}

function ModelField({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <div className="field">
      <label>{label}</label>
      <input className="input mono" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </div>
  );
}

function ImgszField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <div className="field">
      <label>{label}</label>
      <div className="row" style={{ gap: 8 }}>
        <input
          className="input mono"
          type="number"
          value={value}
          min={32}
          max={4096}
          step={32}
          onChange={(e) => {
            const v = Number(e.target.value);
            if (Number.isFinite(v)) onChange(Math.round(v));
          }}
          style={{ width: 92 }}
        />
        <div className="row" style={{ gap: 5 }}>
          {IMGSZ_PRESETS.map((p) => (
            <button
              key={p}
              className={`btn sm ${value === p ? "primary" : "ghost"}`}
              style={{ height: 26, padding: "0 8px", fontSize: 11 }}
              onClick={() => onChange(p)}
            >
              {p}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

function DetectionPreview({
  cameraId,
  person,
  vehicle,
  model,
}: {
  cameraId: string;
  person: ClassParams;
  vehicle: ClassParams;
  model: ModelParams;
}) {
  const [url, setUrl] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const paramsRef = useRef({ person, vehicle, model });
  paramsRef.current = { person, vehicle, model };
  const urlRef = useRef<string | null>(null);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const tick = async () => {
      const p = paramsRef.current;
      try {
        const blob = await v2.previewDetection(cameraId, {
          person_params: p.person,
          vehicle_params: p.vehicle,
          model_params: p.model,
        });
        if (!active) return;
        const u = URL.createObjectURL(blob);
        if (urlRef.current) URL.revokeObjectURL(urlRef.current);
        urlRef.current = u;
        setUrl(u);
        setErr(null);
      } catch (e) {
        if (active) setErr((e as Error).message);
      } finally {
        if (active) {
          setLoading(false);
          timer = setTimeout(tick, 700); // ~1.4 fps
        }
      }
    };
    tick();

    return () => {
      active = false;
      if (timer) clearTimeout(timer);
      if (urlRef.current) {
        URL.revokeObjectURL(urlRef.current);
        urlRef.current = null;
      }
    };
  }, [cameraId]);

  return (
    <div style={{ marginTop: 12 }}>
      <div
        className="viewport bracketed"
        style={{ position: "relative", display: "flex", minHeight: 180, alignItems: "center", justifyContent: "center", overflow: "hidden" }}
      >
        {url ? (
          <img src={url} alt="detection preview" style={{ maxHeight: 360, width: "100%", objectFit: "contain" }} />
        ) : loading ? (
          <Loader2 size={24} className="animate-spin" style={{ color: "var(--text-muted)" }} />
        ) : (
          <span className="metaline" style={{ padding: 16 }}>프레임 없음</span>
        )}
      </div>
      {err && (
        <p className="metaline" style={{ color: "var(--critical)", marginTop: 6, wordBreak: "break-all" }}>
          프리뷰 실패: {err} — 엣지 스트림이 켜져 있는지 확인하세요.
        </p>
      )}
      <p className="metaline" style={{ marginTop: 6 }}>
        초록=보행자, 파랑=차량. 슬라이더 조정 시 다음 프레임부터 반영(~1.4fps).
      </p>
    </div>
  );
}
