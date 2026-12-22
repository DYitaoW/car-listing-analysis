/** Feature flags for local/core testing. Defaults keep login and account UI off. */

export type AuthFlagState = {
  coreMode: boolean;
  accountsEnabled: boolean;
};

export function parseFlag(value: string | undefined, defaultValue: boolean): boolean {
  if (value == null || value.trim() === "") return defaultValue;
  const normalized = value.trim().toLowerCase();
  if (["1", "true", "yes", "on"].includes(normalized)) return true;
  if (["0", "false", "no", "off"].includes(normalized)) return false;
  return defaultValue;
}

/** When true, hide auth surfaces and run listing analysis anonymously. Default on. */
export const coreMode = parseFlag(process.env.NEXT_PUBLIC_CORE_MODE, true);

/** Opt-in accounts. Ignored while core mode is on. Default off. */
export const accountsEnabled = parseFlag(process.env.NEXT_PUBLIC_AUTH_ENABLED, false);

export function isAuthUiEnabled(
  supabaseConfigured: boolean,
  flags: AuthFlagState = { coreMode, accountsEnabled },
): boolean {
  return !flags.coreMode && flags.accountsEnabled && supabaseConfigured;
}
