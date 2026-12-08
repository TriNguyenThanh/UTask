import { useMemo } from "react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { PageSkeleton } from "@/components/feedback/PageSkeleton";
import { Button } from "@/components/ui/button";
import { useMyWorkOverview } from "@/features/my-work/queries";
import { currentSemesterEnrollments } from "@/features/my-work/currentSemester";
import type { CourseEnrollment } from "@/features/my-work/types";
import { LatestCoursesSection } from "@/features/my-work/components/LatestCoursesSection";
import { MyTasksSection } from "@/features/my-work/components/MyTasksSection";
import { CourseSprintSection } from "@/features/my-work/components/CourseSprintSection";

// ---------------------------------------------------------------------------
// Empty-state pages
// ---------------------------------------------------------------------------

/** Trạng thái 1: chưa có lớp nào trong học kỳ hiện tại. */
function NoCoursesHome() {
  return (
    <div className="page-container px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
      <EmptyState
        title="Bạn chưa có môn học trong học kỳ hiện tại."
        description="Khi được đăng ký môn học, danh sách môn và nhiệm vụ đồ án sẽ xuất hiện tại đây. Liên hệ giảng viên hoặc phòng đào tạo nếu bạn cho rằng đây là nhầm lẫn."
        action={
          <Button asChild variant="default">
            <Link to="/courses">Tham gia lớp</Link>
          </Button>
        }
      />
    </div>
  );
}

/** Trạng thái 2: có lớp nhưng chưa có nhóm. Dẫn tới trang thành lập nhóm của lớp đầu tiên. */
function NoGroupHome({ firstEnrollment }: { firstEnrollment: CourseEnrollment }) {
  return (
    <div className="page-container px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
      <EmptyState
        title="Bạn chưa có nhóm."
        description="Hãy tham gia hoặc thành lập nhóm trong lớp để bắt đầu làm việc với đồ án."
        action={
          <Button asChild variant="default">
            <Link to={`/courses/${encodeURIComponent(firstEnrollment.courseId)}/team`}>
              Đến trang nhóm
            </Link>
          </Button>
        }
      />
    </div>
  );
}

/** Trạng thái 3: có nhóm nhưng chưa có dự án (đề tài chưa được duyệt hoặc chưa tạo workspace). */
function NoProjectHome() {
  return (
    <div className="page-container px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
      <EmptyState
        title="Nhóm của bạn chưa có dự án."
        description="Dự án sẽ xuất hiện sau khi đề tài được giảng viên duyệt và workspace được khởi tạo."
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Stat tile for open pull-requests (hidden when backend does not provide it)
// ---------------------------------------------------------------------------

function OpenPullRequestsStat({ count }: { count: number }) {
  return (
    <div
      className="flex items-center gap-2 rounded-md border bg-card px-4 py-2 text-sm"
      role="status"
      aria-label={`${count} Pull Request đang mở`}
    >
      <span className="font-semibold tabular-nums">{count}</span>
      <span className="text-muted-foreground">PR đang mở</span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

export function MyWorkPage() {
  const overviewQuery = useMyWorkOverview();
  const now = useMemo(() => new Date(), []);

  const overview = overviewQuery.data;
  const enrollments = useMemo(() => currentSemesterEnrollments(overview), [overview]);

  if (overviewQuery.isPending) {
    return <PageSkeleton label="Đang tải bàn làm việc" />;
  }

  if (overviewQuery.isError) {
    return (
      <div className="page-container px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
        <ErrorState
          error={overviewQuery.error}
          onRetry={() => void overviewQuery.refetch()}
        />
      </div>
    );
  }

  // Trạng thái 1: chưa có lớp
  if (!overview || enrollments.length === 0) {
    return <NoCoursesHome />;
  }

  // Trạng thái 2: có lớp, chưa có nhóm (không enrollment nào ở status "assigned")
  const hasGroup = enrollments.some((e) => e.membership.status === "assigned");
  if (!hasGroup) {
    return <NoGroupHome firstEnrollment={enrollments[0]} />;
  }

  // Trạng thái 3: có nhóm, chưa có dự án (tất cả projectId đều null)
  const hasProject = enrollments.some((e) => e.projectId !== null);
  if (!hasProject) {
    return <NoProjectHome />;
  }

  // Trạng thái 4+: có dự án; nếu không có task, MyTasksSection tự hiện thông điệp trống
  const openPR = overview.summary.openPullRequests;

  return (
    <div className="page-container space-y-8 px-4 pt-7 short:pt-4 sm:px-6 lg:px-8">
      {/* Tiêu đề hiển thị nằm ở Top bar. */}
      <h1 className="sr-only">Bàn làm việc của tôi</h1>
      {overview.partial ? (
        <p role="status" className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          Một phần dữ liệu chưa tải được.
        </p>
      ) : null}

      {/* Chỉ hiện khi backend cung cấp số liệu PR (BE-10 pending). */}
      {openPR !== null ? <OpenPullRequestsStat count={openPR} /> : null}

      <MyTasksSection
        tasks={overview.tasks}
        courses={enrollments.map((enrollment) => ({
          id: enrollment.courseId,
          code: enrollment.courseCode,
        }))}
        now={now}
        isLoading={overviewQuery.isFetching && !overview}
        error={null}
        onRetry={() => void overviewQuery.refetch()}
      />

      <CourseSprintSection
        sprints={overview.sprints}
        now={now}
        isLoading={false}
      />

      <LatestCoursesSection enrollments={enrollments} />
    </div>
  );
}
