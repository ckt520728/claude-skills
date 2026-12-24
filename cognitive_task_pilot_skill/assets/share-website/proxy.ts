import { NextResponse, type NextRequest } from 'next/server';
import { createServerClient } from '@supabase/ssr';
import { supabaseConfig } from '@/lib/supabase/config';

/** Every page and every file in public/ needs a signed-in member. */
export async function proxy(request: NextRequest) {
  const onLogin = request.nextUrl.pathname === '/login';
  let response = NextResponse.next({ request });
  let signedIn = false;

  if (supabaseConfig) {
    const supabase = createServerClient(supabaseConfig.url, supabaseConfig.key, {
      cookies: {
        getAll: () => request.cookies.getAll(),
        setAll: (list, headers) => {
          list.forEach(({ name, value }) => request.cookies.set(name, value));
          response = NextResponse.next({ request });
          list.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
          Object.entries(headers ?? {}).forEach(([name, value]) => response.headers.set(name, value));
        },
      },
    });
    // getClaims verifies the token. getSession only reads the cookie, which anyone can forge.
    const { data } = await supabase.auth.getClaims();
    signedIn = Boolean(data?.claims);
  }

  if (signedIn !== onLogin) return response;
  const redirect = NextResponse.redirect(new URL(onLogin ? '/' : '/login', request.url), 303);
  response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
  return redirect;
}

export const config = { matcher: ['/((?!_next/static|favicon.ico).*)'] };
