import type { Album } from "@/api/types";
import { cn } from "@/lib/cn";
import { score as fmt } from "@/lib/format";
import { Cover } from "./Cover";

/** Конверт із платівкою: щойно є бал, вона виїжджає (вищий бал — далі), і бал видно на її наклейці. */
export function Sleeve({ album, value, className }: { album: Album; value?: number; className?: string }) {
  const out = value ? 50 + value : 8;
  return (
    <div className={cn("w-full self-start [container-type:inline-size]", className)}>
    <div className="relative mr-[35%]">
      <div
        aria-hidden="true"
        className="absolute inset-[2%] rounded-full transition-transform duration-300 [transition-timing-function:var(--ease-out)]"
        style={{
          transform: `translateX(${out}%)`,
          background: "repeating-radial-gradient(circle, #161211 0 2px, #24201e 2px 3px)",
          boxShadow: "0 12px 32px -12px rgb(0 0 0 / .9), inset 0 0 0 1px #332d2a",
        }}
      >
        <div className="absolute inset-0 rounded-full" style={{ background: "conic-gradient(from 40deg, transparent 0 8%, rgb(255 255 255 / .09) 13%, transparent 19% 58%, rgb(255 255 255 / .07) 63%, transparent 69%)" }} />
        <div className="absolute inset-[31%] flex items-center justify-end rounded-full bg-accent pr-[5%] text-accent-ink">
          <span className={cn("num text-[5.4cqw] font-bold tracking-tight transition-opacity duration-150", !value && "opacity-0")}>{value ? fmt(value) : ""}</span>
          {!value && <span className="absolute left-1/2 top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-ground" />}
        </div>
      </div>
      <Cover album={album} size="xl" priority />
    </div>
    </div>
  );
}
