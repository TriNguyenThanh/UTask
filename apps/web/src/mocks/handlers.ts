import { isRealService } from "@/lib/config/services";
import { createAdminHandlers } from "@/mocks/handlers/admin";
import { createAiHandlers } from "@/mocks/handlers/ai";
import { createAuthHandlers } from "@/mocks/handlers/auth";
import { createMyWorkHandlers } from "@/mocks/handlers/myWork";
import { createStudentFlowHandlers } from "@/mocks/handlers/studentFlow";
import { createTeacherFlowHandlers } from "@/mocks/handlers/teacherFlow";
import type { MockRepository } from "@/mocks/data/storage";
import type { MockScenario } from "@/mocks/scenarios";
import type { HttpHandler } from "msw";

/** Gốc đường dẫn của dữ liệu demo; các nhóm bên dưới mô phỏng nhiều service nên cần tách theo tiền tố. */
const DEMO_ROOT = "/api/work/api/v1";

/** Service thật đang thay thế route demo này? Route lạ giữ lại để không làm mất mock ngoài ý muốn. */
function isReplacedByRealService(handler: HttpHandler): boolean {
  const path = handler.info.path;
  if (typeof path !== "string") {
    return false;
  }
  // Handler đặt trên tiền tố gateway thật: bỏ khi service tương ứng chạy thật.
  if (path.startsWith("/api/classroom/")) {
    return isRealService("classroom");
  }
  if (!path.startsWith(DEMO_ROOT)) {
    return false;
  }
  const route = path.slice(DEMO_ROOT.length);
  if (route.startsWith("/my-work")) {
    return isRealService("work") && isRealService("classroom");
  }
  if (route.startsWith("/notifications")) {
    return isRealService("notifications");
  }
  if (route.startsWith("/courses") || route.startsWith("/teacher/")) {
    return isRealService("classroom");
  }
  if (route.startsWith("/projects") || route.startsWith("/me/")) {
    return isRealService("work");
  }
  return false;
}

export function createMockHandlers(scenario: MockScenario, repository: MockRepository): HttpHandler[] {
  const demoHandlers = [
    ...createMyWorkHandlers(scenario, repository),
    ...createStudentFlowHandlers(scenario, repository),
    ...createTeacherFlowHandlers(scenario, repository),
  ].filter((handler) => !isReplacedByRealService(handler));

  return [
    // Service thật không còn handler mock: lỗi của service thật không bao giờ rơi về MSW.
    ...(isRealService("auth") ? [] : createAuthHandlers(scenario, repository)),
    ...(isRealService("auth") ? [] : createAdminHandlers(scenario, repository)),
    ...(isRealService("ai") ? [] : createAiHandlers()),
    ...demoHandlers,
  ];
}
