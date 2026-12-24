import Link from 'next/link';
import { notFound } from 'next/navigation';
import { Notes } from '@/components/notes';
import { reading, show, showP, taskById } from '@/lib/site';

const BENCHMARK: Record<string, string> = {
  unverified: '未查核，請勿引用', consistent: '已查核，相符', conflict: '已查核，與文獻不符', different_metric: '已查核，但文獻使用不同指標',
};

export default async function TaskPage({ params }: { params: Promise<{ id: string }> }) {
  const task = taskById.get(decodeURIComponent((await params).id));
  if (!task) notFound();
  const result = task.result;
  return (
    <>
      <p><Link href="/">回到作業清單</Link></p>
      <h1>{task.id} {task.name}</h1>
      {task.oneShot && <p className="notice">這項作業只有第一次做有效。之後可能成為受試者的人，請不要閱讀本頁。</p>}
      <p>{task.statement}</p>
      {task.dvNote && <p className="notice">{task.dvNote}</p>}
      <h2>結果</h2>
      <p>{reading(task)}</p>
      {result && (
        <div className="scroll">
          <table>
            <tbody>
              <tr><th>主要指標</th><td>{task.metric}</td></tr>
              <tr><th>人數</th><td>{result.n}</td></tr>
              <tr><th>估計值（95% CI）</th><td>{show(result.estimate)} [{show(result.ciLow)}, {show(result.ciHigh)}] {task.unit}</td></tr>
              <tr><th>p（Holm 校正後）</th><td>{showP(result.p)}（{showP(result.pHolm)}）</td></tr>
              <tr><th>品質檢查</th><td>{result.qcStatus === 'NORMAL' ? '未觸發已實作的檢查' : result.qcStatus}</td></tr>
              {result.note && <tr><th>附註</th><td>{result.note}</td></tr>}
              {task.benchmark && <tr><th>文獻參考範圍</th><td>{task.benchmark}（{BENCHMARK[task.benchmarkStatus]}）</td></tr>}
            </tbody>
          </table>
        </div>
      )}
      <Notes taskId={task.id} />
    </>
  );
}
