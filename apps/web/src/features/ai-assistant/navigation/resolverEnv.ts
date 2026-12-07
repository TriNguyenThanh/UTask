import type { AiPageContext } from "@/features/ai-assistant/context/pageContext";
import { getCourseDirectory } from "@/features/ai-assistant/data/courseDirectory";
import { getProjectDirectory } from "@/features/ai-assistant/data/projectDirectory";
import type { ResolverEnv } from "@/features/ai-assistant/navigation/resolver";
import type { AuthUser } from "@/features/auth/types";
import { isAiAvailable, isRealService } from "@/lib/config/services";

/** Đọc kho danh sách và cờ dịch vụ tại thời điểm gọi. `context` do nơi gọi chọn: ngữ cảnh hiện tại hoặc ảnh chụp lúc gửi. */
export function createResolverEnv(user: AuthUser | null | undefined, context: AiPageContext): ResolverEnv {
  return {
    user,
    context,
    projects: getProjectDirectory(),
    courses: getCourseDirectory(),
    workEnabled: isRealService("work"),
    integrationsEnabled: isRealService("integrations"),
    aiAvailable: isAiAvailable(),
  };
}
