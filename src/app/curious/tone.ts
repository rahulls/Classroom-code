import type { ItemStatus } from "@/modules/curious/store";

export const TONE: Record<ItemStatus, "ok" | "warn" | "bad" | "neutral" | "accent"> = {
  writing: "accent",
  facts: "warn",
  pictures: "warn",
  making: "accent",
  review: "warn",
  uploading: "accent",
  uploaded: "ok",
  rejected: "neutral",
  failed: "bad",
};
