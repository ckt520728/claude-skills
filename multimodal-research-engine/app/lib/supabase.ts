import { createClient, type SupabaseClient } from '@supabase/supabase-js'

/** 未設定環境變數時回傳 null，呼叫端改用內附資料。 */
export function supabase(): SupabaseClient | null {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
  return url && key ? createClient(url, key, { auth: { persistSession: false } }) : null
}
