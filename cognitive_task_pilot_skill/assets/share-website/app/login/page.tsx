import { supabaseConfig } from '@/lib/supabase/config';
import { site } from '@/lib/site';
import { LoginForm } from './login-form';

export default function LoginPage() {
  return (
    <div className="login">
      <h1>{site.title}</h1>
      {supabaseConfig ? <LoginForm /> : <p>網站還沒有連上 Supabase，所以暫時不開放。請在 Vercel 設定兩個 Supabase 環境變數，再重新部署。</p>}
    </div>
  );
}
