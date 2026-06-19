/**
 * Fabric.js 캔버스(선 편집기·미리보기) 색 — Fabric 은 CSS 변수를 직접 못 읽으므로
 * fluxite.css 디자인 토큰의 hex 미러를 한 곳에 모음. chartTheme(Recharts) 와 동일 계열.
 * 보행자 선=민트(inflow), 차량 선=앰버(vehicle), 라벨 텍스트·캔버스 배경=어두운 --bg.
 */
export const LINE = {
  person: "#2FE6A0", // --inflow
  vehicle: "#F5A524", // --vehicle
  labelText: "#0A0E14", // 밝은 선 위 어두운 라벨 글자 = --bg
  canvasBg: "#0A0E14", // 캔버스 배경 = --bg
  handleFill: "#11161F", // 핸들 채움 = --surface
} as const;
