import { useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";

import { ApiError } from "@/lib/api/errors";

/** Vì sao trang đích không hiện được nội dung. `load_failed` gồm lỗi mạng và mọi lỗi tải khác. */
export type DestinationFailureReason = "not_found" | "forbidden" | "load_failed";

export interface DestinationFailure {
  /** Đường dẫn (không gồm query) của trang bị lỗi: dùng để đối chiếu với lần điều hướng gần nhất của trợ lý. */
  pathname: string;
  reason: DestinationFailureReason;
}

type Listener = (failure: DestinationFailure) => void;

const listeners: Listener[] = [];

/** Đăng ký nhận lỗi tải trang đích; trả về hàm hủy đăng ký. Chỉ trợ lý đăng ký, nên không cần kho trạng thái. */
export function subscribeDestinationFailure(listener: Listener): () => void {
  listeners.push(listener);
  return () => {
    const index = listeners.indexOf(listener);
    if (index >= 0) listeners.splice(index, 1);
  };
}

function reasonOf(error: unknown): DestinationFailureReason {
  if (error instanceof ApiError && error.status === 404) return "not_found";
  if (error instanceof ApiError && error.status === 403) return "forbidden";
  return "load_failed";
}

/**
 * Trang (layout) gọi hook này với lỗi tải dữ liệu của chính nó để trợ lý biết lần điều hướng vừa rồi không tới được nội dung.
 * Hook không đổi gì trên trang; không có trợ lý đang chờ thì tín hiệu bị bỏ. Chỉ phát khi có lỗi mới, không phát lại mỗi lần vẽ.
 */
export function useReportDestinationFailure(error: unknown): void {
  const { pathname } = useLocation();
  // Lỗi có sẵn trong bộ nhớ đệm ngay lúc gắn kết: dữ liệu đang được tải lại, chờ kết quả mới thay vì báo lỗi cũ.
  const seen = useRef(false);
  useEffect(() => {
    const isFirstPass = !seen.current;
    seen.current = true;
    if (isFirstPass || error === null || error === undefined) return;
    const failure: DestinationFailure = { pathname, reason: reasonOf(error) };
    for (const listener of [...listeners]) listener(failure);
  }, [error, pathname]);
}
