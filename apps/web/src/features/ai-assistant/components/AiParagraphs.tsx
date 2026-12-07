import { cn } from "@/lib/utils";

/** Tách văn bản theo dòng trống thành các đoạn, giữ xuống dòng đơn. Dùng chung cho mọi loại tin nhắn. */
export function AiParagraphs({ text, className }: Readonly<{ text: string; className?: string }>) {
  return (
    <>
      {text.split(/\n{2,}/).map((paragraph, index) => (
        <p key={index} className={cn("whitespace-pre-wrap break-words", className)}>
          {paragraph}
        </p>
      ))}
    </>
  );
}
