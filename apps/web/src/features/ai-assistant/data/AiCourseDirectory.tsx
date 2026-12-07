import { useEffect, useMemo } from "react";

import { publishCourseDirectory } from "@/features/ai-assistant/data/courseDirectory";
import { useTeacherCourses } from "@/lib/query/teacherFlowHooks";

/**
 * Đẩy danh sách lớp của giảng viên vào kho cho resolver. `useTeacherCourses` đã tự chọn nguồn thật/mẫu nên không cần
 * nhánh. Chỉ dựng khi khung chat đang mở và tài khoản được vào khu giảng viên.
 */
export function AiCourseDirectory() {
  const { data, isError } = useTeacherCourses();
  const entries = useMemo(
    () =>
      data?.courses.map((course) => ({
        courseId: course.courseId,
        name: course.name,
        courseCode: course.courseCode,
        section: course.section,
      })),
    [data],
  );

  useEffect(() => {
    if (entries) publishCourseDirectory({ status: "ready", entries });
    else publishCourseDirectory({ status: isError ? "error" : "loading", entries: [] });
  }, [entries, isError]);

  return null;
}
