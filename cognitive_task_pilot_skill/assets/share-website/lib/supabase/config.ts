const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;

/** null until both values are set. The site then stays closed instead of becoming public. */
export const supabaseConfig = url && key ? { url, key } : null;
