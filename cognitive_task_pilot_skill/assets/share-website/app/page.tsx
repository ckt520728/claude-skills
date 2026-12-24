import Link from 'next/link';
import { signOut } from './login/actions';
import { show, showP, site } from '@/lib/site';

const DESIGN: Record<string, string> = { one_sample: '受試者內差值', between: '兩組比較', proportion: '比例', estimate: '只給估計' };

export default function Home() {
  const simulated = site.tasks.some((task) => task.result?.simulated);
  return (
    <>
      <header>
        <h1>{site.title}</h1>
        <form action={signOut}><button>登出</button></form>
      </header>
      {simulated && <p className="notice">標示「模擬」的數字由程式產生，效應是事先設定的，不能當作研究證據。</p>}
      <div className="scroll">
        <table>
          <thead><tr><th>作業</th><th>分析方式</th><th>資料</th><th>人數</th><th>估計值</th><th>校正後 p</th></tr></thead>
          <tbody>
            {site.tasks.map((task) => (
              <tr key={task.id}>
                <td><Link href={`/tasks/${encodeURIComponent(task.id)}`}>{task.id} {task.name}</Link></td>
                <td>{DESIGN[task.design]}</td>
                <td>{task.result ? (task.result.simulated ? '模擬' : '實測') : '沒有資料'}</td>
                <td>{task.result?.n ?? '—'}</td>
                <td>{show(task.result?.estimate ?? null)} {task.result && task.unit}</td>
                <td>{showP(task.result?.pHolm ?? null)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {site.familySize !== null && <p className="fine">p 值以 Holm 法校正，共 {site.familySize} 項檢定。</p>}
    </>
  );
}
