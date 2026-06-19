import { createContext, useContext } from "react";
import type { SitePayload } from "@/types";

// 현재 선택된 site (URL :siteId 로부터 SiteLayout 이 해석해 공급). 진실의 원천은 URL param.
const SiteContext = createContext<SitePayload | null>(null);

export const SiteProvider = SiteContext.Provider;

export function useSite(): SitePayload {
  const site = useContext(SiteContext);
  if (!site) throw new Error("useSite 는 SiteLayout(/sites/:siteId) 안에서만 사용할 수 있습니다");
  return site;
}
