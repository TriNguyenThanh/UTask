import { useEffect, useId, useMemo, useSyncExternalStore } from "react";
import { useLocation } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";

/** Trang hiện tại mà trợ lý "đang đứng cạnh". Chỉ chứa nhãn và mã định danh, không chứa nội dung nghiệp vụ. */
export interface AiPageContext {
  pageType: "myWork" | "projects" | "project" | "courses" | "teacherCourse" | "settings" | "admin" | "other";
  projectId?: string;
  projectName?: string;
  projectRole?: "LEADER" | "MEMBER" | null;
  courseId?: string;
  courseName?: string;
  issueKey?: string;
  /** Nhãn hiển thị cho người dùng, ví dụ "Dự án Thư viện / Bảng công việc". */
  displayLabel: string;
}

interface AiPageContextRecord {
  value: AiPageContext;
  ownerId: string;
  pathname: string;
  userId: string;
}

let record: AiPageContextRecord | null = null;
const listeners = new Set<() => void>();

function emit() {
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getRecord() {
  return record;
}

/** Đặt lại toàn bộ khi đổi tài khoản, để ngữ cảnh của người trước không còn trong bộ nhớ. */
export function resetAiPageContext() {
  if (!record) return;
  record = null;
  emit();
}

/** Bảng tĩnh cho các trang không tự đăng ký ngữ cảnh. Trang chi tiết dự án/lớp chưa đăng ký thì không đoán. */
export function derivePageContextFromPath(pathname: string): AiPageContext {
  if (pathname === "/my-work") return { pageType: "myWork", displayLabel: "Bàn làm việc" };
  if (pathname === "/projects") return { pageType: "projects", displayLabel: "Danh sách dự án" };
  if (pathname === "/courses") return { pageType: "courses", displayLabel: "Môn học" };
  if (pathname === "/notifications") return { pageType: "other", displayLabel: "Thông báo" };
  if (pathname.startsWith("/settings")) return { pageType: "settings", displayLabel: "Cài đặt" };
  if (pathname.startsWith("/admin")) return { pageType: "admin", displayLabel: "Quản trị" };
  return { pageType: "other", displayLabel: "UTask" };
}

/**
 * Trang gọi hook này (một dòng) để báo ngữ cảnh của mình. Bản ghi gắn với `pathname` và `userId` lúc ghi, và
 * chỉ bị xóa bởi chính trang đã ghi: route cũ unmount sau khi route mới mount nên không được xóa nhầm.
 */
export function useRegisterAiPageContext(value: AiPageContext | null): void {
  const ownerId = useId();
  const { pathname } = useLocation();
  const userId = useAuth().user?.id ?? null;
  const pageType = value?.pageType;
  const displayLabel = value?.displayLabel;
  const projectId = value?.projectId;
  const projectName = value?.projectName;
  const projectRole = value?.projectRole;
  const courseId = value?.courseId;
  const courseName = value?.courseName;
  const issueKey = value?.issueKey;

  useEffect(() => {
    if (!pageType || !displayLabel || !userId) return;
    record = {
      value: { pageType, displayLabel, projectId, projectName, projectRole, courseId, courseName, issueKey },
      ownerId,
      pathname,
      userId,
    };
    emit();
    return () => {
      if (record?.ownerId !== ownerId) return;
      record = null;
      emit();
    };
  }, [pageType, displayLabel, projectId, projectName, projectRole, courseId, courseName, issueKey, ownerId, pathname, userId]);
}

/**
 * Ngữ cảnh dùng trong chat. Bản ghi của trang khác hoặc của tài khoản khác không bao giờ được dùng, kể cả khi
 * route mới chưa kịp đăng ký: khi đó chỉ còn nhãn suy từ đường dẫn.
 */
export function useAiPageContext(): AiPageContext {
  const current = useSyncExternalStore(subscribe, getRecord);
  const { pathname } = useLocation();
  const userId = useAuth().user?.id ?? null;
  const derived = useMemo(() => derivePageContextFromPath(pathname), [pathname]);
  if (current && current.pathname === pathname && current.userId === userId) return current.value;
  return derived;
}
