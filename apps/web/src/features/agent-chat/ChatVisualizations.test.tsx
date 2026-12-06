import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ChatVisualization } from "@/lib/api/chat/dto";
import { ChatVisualizations } from "./ChatVisualizations";

describe("ChatVisualizations", () => {
  it("renders KPI grid, horizontal bar, vertical/stacked bar, donut, and safe table widgets", async () => {
    const onToggleExpand = vi.fn();
    const visualizations: ChatVisualization[] = [
      {
        type: "kpi_grid",
        title: "Tổng quan tiến độ",
        subtitle: "Sprint 1",
        items: [
          {
            label: "Tỷ lệ hoàn thành",
            value: 62.5,
            unit: "%",
            context_text: "5/8 công việc",
            tone: "primary",
          },
          {
            label: "Chưa có giá trị",
            value: null,
            tone: "neutral",
          },
        ],
      },
      {
        type: "chart",
        chart_kind: "horizontal_bar",
        title: "Khối lượng theo thành viên",
        unit: "điểm",
        categories: ["Nguyễn Văn Minh", "Trần Thị Linh"],
        series: [{ name: "Khối lượng", values: [12, 8], tone: "info" }],
      },
      {
        type: "chart",
        chart_kind: "stacked_bar",
        title: "So sánh Sprint",
        unit: "việc",
        categories: ["Sprint 0", "Sprint 1"],
        series: [
          { name: "Hoàn thành", values: [4, 5], tone: "success" },
          { name: "Còn lại", values: [0, 3], tone: "warning" },
        ],
      },
      {
        type: "chart",
        chart_kind: "donut",
        title: "Phân bố trạng thái",
        unit: "việc",
        categories: ["Hoàn thành", "Đang làm"],
        series: [{ name: "Số việc", values: [5, 3], tone: "primary" }],
      },
      {
        type: "table",
        title: "Chi tiết theo thành viên",
        columns: [
          { key: "member", label: "Thành viên", align: "left" },
          { key: "workload", label: "Khối lượng (điểm)", align: "right" },
          { key: "capacity", label: "Năng lực (giờ/tuần)", align: "right" },
        ],
        rows: [
          { member: '<img src=x onerror="alert(1)">', workload: 12, capacity: 20 },
          { member: "Linh", workload: 8, capacity: null },
        ],
      },
    ];

    const user = userEvent.setup();
    const { container } = render(
      <ChatVisualizations
        visualizations={visualizations}
        expanded={false}
        onToggleExpand={onToggleExpand}
      />,
    );

    expect(screen.getByText("Tổng quan tiến độ")).toBeInTheDocument();
    expect(screen.getByText("62,5%")).toBeInTheDocument();
    expect(screen.getByText("5/8 công việc")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(2);

    expect(screen.getByText("Nguyễn Văn Minh")).toBeInTheDocument();
    expect(screen.getByText("12 điểm")).toBeInTheDocument();

    expect(
      screen.getByRole("img", { name: "So sánh Sprint" }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", {
        name: "Sprint 1 (Hoàn thành: 5 việc, Còn lại: 3 việc)",
      }),
    );
    expect(
      screen.getByText("Hoàn thành: 5 việc · Còn lại: 3 việc"),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("img", { name: "Phân bố trạng thái" }),
    ).toBeInTheDocument();
    expect(screen.getByText("5 việc (63%)")).toBeInTheDocument();

    expect(container.querySelector("img")).toBeNull();
    expect(
      screen.getByText('<img src=x onerror="alert(1)">'),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Mở rộng bảng" }));
    expect(onToggleExpand).toHaveBeenCalledTimes(1);
  });

  it("handles zero-value bar charts without NaN coordinates", () => {
    const { container } = render(
      <ChatVisualizations
        visualizations={[
          {
            type: "chart",
            chart_kind: "bar",
            title: "Công việc quá hạn",
            unit: "việc",
            categories: ["Sprint 1"],
            series: [{ name: "Quá hạn", values: [0], tone: "danger" }],
          },
        ]}
      />,
    );

    expect(screen.getByRole("img", { name: "Công việc quá hạn" })).toBeInTheDocument();
    expect(container.innerHTML).not.toContain("NaN");
  });
});
