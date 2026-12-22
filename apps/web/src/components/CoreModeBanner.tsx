import { coreMode } from "@/lib/features";

export function CoreModeBanner() {
  if (!coreMode) return null;
  return (
    <p className="border-b border-[var(--line)] bg-paper px-5 py-2 text-center text-xs text-muted md:px-8">
      Core mode: login is off. Check listings without an account.
    </p>
  );
}
