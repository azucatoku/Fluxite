// Google Identity Services(GIS)를 CDN에서 1회 로드 + 로그인 버튼 렌더.
// npm 의존성 없음(leaflet 패턴). client_id = import.meta.env.VITE_GOOGLE_CLIENT_ID (공개값).

const GIS_SRC = "https://accounts.google.com/gsi/client";

// 사용하는 부분만 최소 타입.
interface GoogleCredentialResponse {
  credential: string; // id_token (JWT)
}
interface GoogleIdApi {
  initialize(cfg: {
    client_id: string;
    callback: (resp: GoogleCredentialResponse) => void;
  }): void;
  renderButton(el: HTMLElement, opts: Record<string, unknown>): void;
}
declare global {
  interface Window {
    google?: { accounts: { id: GoogleIdApi } };
  }
}

let loadPromise: Promise<GoogleIdApi> | null = null;

export function loadGis(): Promise<GoogleIdApi> {
  if (window.google?.accounts?.id) return Promise.resolve(window.google.accounts.id);
  if (loadPromise) return loadPromise;
  loadPromise = new Promise<GoogleIdApi>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = GIS_SRC;
    s.async = true;
    s.onload = () => {
      if (window.google?.accounts?.id) resolve(window.google.accounts.id);
      else reject(new Error("GIS 로드 후에도 google.accounts.id 없음"));
    };
    s.onerror = () => reject(new Error("Google 로그인 스크립트 로드 실패 (오프라인?)"));
    document.head.appendChild(s);
  });
  return loadPromise;
}

export const GOOGLE_CLIENT_ID: string = import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "";

/** 버튼을 el 에 렌더. 로그인 성공 시 onCredential(id_token) 호출. client id 미설정 시 throw. */
export async function renderGoogleButton(
  el: HTMLElement,
  onCredential: (credential: string) => void,
  opts?: Record<string, unknown>,
): Promise<void> {
  if (!GOOGLE_CLIENT_ID) throw new Error("VITE_GOOGLE_CLIENT_ID 가 설정되지 않았습니다 (frontend/.env)");
  const id = await loadGis();
  id.initialize({
    client_id: GOOGLE_CLIENT_ID,
    callback: (resp) => onCredential(resp.credential),
  });
  id.renderButton(el, { theme: "outline", size: "large", text: "signin_with", shape: "pill", ...opts });
}
