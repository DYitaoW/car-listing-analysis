import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { isAuthUiEnabled } from "@/lib/features";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim() ?? "";
const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY?.trim() ?? "";

/** True when Supabase project keys are present, regardless of core mode. */
export const supabaseKeysPresent = Boolean(url && anonKey);

/** True when the site should show login/settings and attach bearer tokens. */
export const supabaseConfigured = isAuthUiEnabled(supabaseKeysPresent);

let client: SupabaseClient | null = null;

export function getSupabase(): SupabaseClient | null {
  if (!supabaseConfigured) return null;
  if (!client) {
    client = createClient(url, anonKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    });
  }
  return client;
}
