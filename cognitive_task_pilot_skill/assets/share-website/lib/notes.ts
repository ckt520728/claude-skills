'use server';

import { createClient } from '@/lib/supabase/server';
import { taskById } from '@/lib/site';

export type Note = { id: string; body: string; author: string; createdAt: string; mine: boolean };
type Result<T> = { data: T; error?: undefined } | { data?: undefined; error: string };

export async function listNotes(taskId: string): Promise<Result<Note[]>> {
  const supabase = await createClient();
  const { data: auth } = await supabase.auth.getClaims();
  const { data, error } = await supabase.from('task_notes')
    .select('id, body, author_id, author_email, created_at').eq('task_id', taskId).order('created_at');
  if (error) {
    console.error('listNotes', error);
    return { error: '筆記載入失敗，請重新整理頁面。' };
  }
  return {
    data: data.map((n) => ({ id: n.id, body: n.body, author: n.author_email, createdAt: n.created_at, mine: n.author_id === auth?.claims.sub })),
  };
}

export async function addNote(taskId: string, text: string): Promise<Result<true>> {
  const body = text.trim();
  if (!taskById.has(taskId) || !body || body.length > 4000) return { error: '筆記需要 1 至 4000 字。' };
  const supabase = await createClient();
  const { error } = await supabase.from('task_notes').insert({ task_id: taskId, body });
  if (error) {
    console.error('addNote', error);
    return { error: '筆記沒有儲存，請再試一次。' };
  }
  return { data: true };
}

export async function deleteNote(id: string): Promise<Result<true>> {
  const supabase = await createClient();
  // RLS hides other people's rows from DELETE without an error, so check that a row came back.
  const { data, error } = await supabase.from('task_notes').delete().eq('id', id).select('id');
  if (error || !data.length) {
    if (error) console.error('deleteNote', error);
    return { error: '筆記沒有刪除，請再試一次。' };
  }
  return { data: true };
}
