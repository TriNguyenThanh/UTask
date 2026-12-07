import { sectionPanelClass } from "@/components/layout/sectionPanel";
import { ClipboardList } from "lucide-react";
import { useMemo, useRef, useState } from "react";

import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { MyTask } from "@/features/my-work/types";
import { tasksForBucket, type TaskBucketId } from "@/features/my-work/taskFilters";
import { TaskRow } from "@/features/my-work/components/TaskRow";
import { cn } from "@/lib/utils";

const buckets: { id: TaskBucketId; label: string }[] = [
  { id: "today", label: "Hôm nay" },
  { id: "week", label: "Tuần này" },
  { id: "overdue", label: "Quá hạn" },
  { id: "undated", label: "Chưa đặt hạn" },
];

interface CourseOption {
  id: string;
  code: string;
}

function MyTasksSkeleton() {
  return (
    <div className="space-y-3" role="status" aria-label="Đang tải nhiệm vụ">
      <Skeleton className="h-14 w-full" />
      <Skeleton className="h-14 w-full" />
      <Skeleton className="h-14 w-full" />
    </div>
  );
}

const EMPTY_BUCKET_DESCRIPTIONS: Record<TaskBucketId, string> = {
  overdue: "Bạn không có nhiệm vụ nào quá hạn. Tiếp tục phát huy!",
  today: "Không có việc gì cần làm trong hôm nay. Xem tab 'Tuần này' để chuẩn bị trước.",
  undated: "Mọi nhiệm vụ đang mở của bạn đều đã có hạn.",
  week: "Không có nhiệm vụ nào trong 7 ngày tới.",
};

const TAB_ID_PREFIX = "my-tasks-bucket";

function TaskBucketTabs({
  bucket,
  overdueCount,
  onSelect,
}: Readonly<{ bucket: TaskBucketId; overdueCount: number; onSelect: (id: TaskBucketId) => void }>) {
  const tabsRef = useRef<Record<string, HTMLButtonElement | null>>({});

  // Bàn phím đi giữa các tab bằng phím mũi tên, Home và End (chuẩn WAI-ARIA tablist).
  function moveTo(index: number) {
    const next = buckets[(index + buckets.length) % buckets.length];
    onSelect(next.id);
    tabsRef.current[next.id]?.focus();
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLButtonElement>, index: number) {
    const moves: Record<string, number | undefined> = {
      ArrowRight: index + 1,
      ArrowDown: index + 1,
      ArrowLeft: index - 1,
      ArrowUp: index - 1,
      Home: 0,
      End: buckets.length - 1,
    };
    const target = moves[event.key];
    if (target === undefined) return;
    event.preventDefault();
    moveTo(target);
  }

  return (
    <div
      className="flex items-center gap-1 rounded-md bg-secondary p-0.5 text-xs font-medium"
      role="tablist"
      aria-label="Phạm vi thời gian nhiệm vụ"
    >
      {buckets.map((item, index) => {
        const active = bucket === item.id;
        return (
          <button
            key={item.id}
            id={`${TAB_ID_PREFIX}-${item.id}`}
            ref={(node) => {
              tabsRef.current[item.id] = node;
            }}
            type="button"
            role="tab"
            aria-selected={active}
            aria-controls={`${TAB_ID_PREFIX}-panel`}
            tabIndex={active ? 0 : -1}
            onClick={() => onSelect(item.id)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={cn(
              "flex items-center gap-1 rounded px-3 py-1 transition-colors",
              active
                ? "bg-card font-semibold text-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            {item.id === "overdue" && overdueCount > 0 ? (
              <span className="flex size-4 items-center justify-center rounded-full bg-red-100 text-[10px] font-bold text-red-700">
                {overdueCount}
              </span>
            ) : null}
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

function MyTasksContent({
  error,
  isLoading,
  visibleTasks,
  bucket,
  now,
  onRetry,
}: Readonly<{
  error: unknown;
  isLoading: boolean;
  visibleTasks: readonly MyTask[];
  bucket: TaskBucketId;
  now: Date;
  onRetry: () => void;
}>) {
  if (error) {
    return <ErrorState error={error} onRetry={onRetry} />;
  }
  if (isLoading) {
    return <MyTasksSkeleton />;
  }
  if (visibleTasks.length === 0) {
    return <EmptyState title="Không có nhiệm vụ" description={EMPTY_BUCKET_DESCRIPTIONS[bucket]} />;
  }
  return (
    <ul className="divide-y border-y">
      {visibleTasks.map((task) => (
        <TaskRow key={task.id} task={task} now={now} />
      ))}
    </ul>
  );
}

export function MyTasksSection({
  tasks,
  courses,
  now,
  isLoading,
  error,
  onRetry,
}: {
  tasks: MyTask[];
  courses: CourseOption[];
  now: Date;
  isLoading: boolean;
  error: unknown;
  onRetry: () => void;
}) {
  const [bucket, setBucket] = useState<TaskBucketId>("today");
  const [courseFilter, setCourseFilter] = useState<string>("all");

  const visibleTasks = useMemo(() => {
    const inBucket = tasksForBucket(tasks, bucket, now);
    if (courseFilter === "all") {
      return inBucket;
    }
    return inBucket.filter((task) => task.courseId === courseFilter);
  }, [tasks, bucket, courseFilter, now]);

  const overdueCount = tasksForBucket(tasks, "overdue", now).length;

  return (
    <section id="my-tasks" aria-labelledby="my-tasks-title" className={`space-y-3 scroll-mt-24 ${sectionPanelClass}`}>
      <div className="flex flex-col gap-2 border-b pb-2.5 sm:flex-row sm:items-center sm:justify-between">
        <h2 id="my-tasks-title" className="flex items-center gap-2 text-base font-bold">
          <ClipboardList className="size-5 text-primary" aria-hidden />
          Nhiệm vụ của tôi
        </h2>
        <div className="flex items-center gap-2">
          {courses.length > 1 ? (
            <Select value={courseFilter} onValueChange={setCourseFilter}>
              <SelectTrigger
                size="sm"
                className="text-xs"
                aria-label="Lọc nhiệm vụ theo môn học"
              >
                <SelectValue placeholder="Tất cả môn học" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all" className="text-xs">Tất cả môn học</SelectItem>
                {courses.map((course) => (
                  <SelectItem key={course.id} value={course.id} className="text-xs">
                    {course.code}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : null}
          <TaskBucketTabs bucket={bucket} overdueCount={overdueCount} onSelect={setBucket} />
        </div>
      </div>

      <div
        id={`${TAB_ID_PREFIX}-panel`}
        role="tabpanel"
        aria-labelledby={`${TAB_ID_PREFIX}-${bucket}`}
        tabIndex={0}
      >
        <MyTasksContent
          error={error}
          isLoading={isLoading}
          visibleTasks={visibleTasks}
          bucket={bucket}
          now={now}
          onRetry={onRetry}
        />
      </div>
    </section>
  );
}