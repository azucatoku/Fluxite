// 역할(RBAC) 공용 상수 — Account/UserManagement/Header 중복 정의 제거.
import type { Role } from "@/types";

export const ROLES: Role[] = ["master", "admin", "viewer"];

export const ROLE_LABEL: Record<Role, string> = {
  master: "마스터",
  admin: "관리자",
  viewer: "뷰어",
};

export const ROLE_LEVEL: Record<Role, number> = { viewer: 0, admin: 1, master: 2 };
