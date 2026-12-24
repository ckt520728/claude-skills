'use client';

import { useActionState } from 'react';
import { signIn } from './actions';

export function LoginForm() {
  const [state, action, pending] = useActionState(signIn, { error: '', email: '' });
  return (
    <form action={action}>
      <p>帳號由管理者建立。</p>
      <label htmlFor="email">電子郵件</label>
      <input id="email" name="email" type="email" autoComplete="email" defaultValue={state.email} required />
      <label htmlFor="password">密碼</label>
      <input id="password" name="password" type="password" autoComplete="current-password" required />
      {state.error && <p className="error" role="alert">{state.error}</p>}
      <button disabled={pending}>{pending ? '登入中' : '登入'}</button>
    </form>
  );
}
