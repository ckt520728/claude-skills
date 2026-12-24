'use client';

import { useCallback, useEffect, useState } from 'react';
import { addNote, deleteNote, listNotes, type Note } from '@/lib/notes';

const when = new Intl.DateTimeFormat('zh-TW', { dateStyle: 'medium', timeStyle: 'short' });
const OFFLINE = '連線失敗，請再試一次。';

export function Notes({ taskId }: { taskId: string }) {
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);

  const load = useCallback(async () => {
    const result = await listNotes(taskId).catch(() => ({ error: OFFLINE, data: undefined }));
    if (result.data) setNotes(result.data);
    else setError(result.error);
  }, [taskId]);
  useEffect(() => { void load(); }, [load]);

  async function run(action: () => Promise<{ error?: string }>, done: () => void) {
    setBusy(true);
    setError('');
    const result = await action().catch(() => ({ error: OFFLINE }));
    if (result.error) setError(result.error);
    else { done(); await load(); }
    setBusy(false);
  }

  return (
    <section>
      <h2>共用筆記</h2>
      <p className="fine">所有登入的成員都看得到。請勿輸入受試者姓名或其他可識別個人的資料。</p>
      {!notes && !error && <p className="fine">載入中</p>}
      {notes?.length === 0 && <p>還沒有筆記。</p>}
      <ul className="notes">
        {notes?.map((note) => (
          <li key={note.id}>
            <p className="fine">{note.author}，{when.format(new Date(note.createdAt))}</p>
            <p className="note-body">{note.body}</p>
            {note.mine && (confirming === note.id ? (
              <p>
                刪除後無法復原。
                <button disabled={busy} onClick={() => run(() => deleteNote(note.id), () => setConfirming(null))}>確定刪除</button>
                <button onClick={() => setConfirming(null)}>保留</button>
              </p>
            ) : <button onClick={() => setConfirming(note.id)}>刪除</button>)}
          </li>
        ))}
      </ul>
      <form onSubmit={(event) => { event.preventDefault(); void run(() => addNote(taskId, draft), () => setDraft('')); }}>
        <label htmlFor="note">新增筆記</label>
        <textarea id="note" rows={3} maxLength={4000} value={draft} onChange={(event) => setDraft(event.target.value)} />
        {error && <p className="error" role="alert">{error}</p>}
        <button disabled={busy || !draft.trim()}>{busy ? '處理中' : '儲存筆記'}</button>
      </form>
    </section>
  );
}
