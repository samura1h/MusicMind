import type { InputHTMLAttributes } from "react";
import { Input } from "@/components/ui";

const today = () => new Date().toLocaleDateString("sv"); // 2026-12-27 за місцевим часом

export const validBirthDate = (value: string) => value >= "1900-01-01" && value <= today();

export function BirthDateInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <Input {...props} type="date" min="1900-01-01" max={today()} autoComplete="bday" className="[color-scheme:dark]" />;
}
