import Link from 'next/link'
import { BASE_PATH } from '@/lib/base-path'

export default function Home() {
  return (
    <>
      <section className="hero">
        <div>
          <h1>多模態研究引擎</h1>
          <p className="lead">從資料配對、品質檢核到模型比較，再到蛋白質的 3D 結構，看不同模態的資料如何進入同一個研究流程。</p>
          <Link className="primary" href="/structures">探索 3D 結構</Link>
          <a className="secondary" href="#engine">試看分析案例</a>
        </div>
        <figure className="figure">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`${BASE_PATH}/structures/PTX3.png`} width={1200} height={640} alt="PTX3 的 AlphaFold 預測結構，飄帶圖依 pLDDT 著色" />
          <figcaption>PTX3 的 AlphaFold DB 預測結構，顏色代表信心</figcaption>
        </figure>
      </section>

      <section className="section" id="engine">
        <h2>多模態分析流程</h2>
        <p>依「匯入資料、配對與 QC、實驗設定、結果比較」四步操作。可切換內建範例和驗收資料，每個選項都對應原 Python 引擎的固定輸出。</p>
        <p><a href={`${BASE_PATH}/legacy/workbench.html`} target="_blank" rel="noopener">在新視窗開啟完整工作台</a></p>
        <iframe title="ICMOL 四步驟工作台" id="workbench" src={`${BASE_PATH}/legacy/workbench.html`} loading="lazy" />
      </section>

      <section id="structure" className="section">
        <h2>蛋白質結構與質譜</h2>
        <div className="cards">
          <article>
            <h3>AlphaFold 3D 結構</h3>
            <p>旋轉 PTX3、FGF19、IL-17A 或任一 UniProt 蛋白的預測結構，查看 pLDDT 與 PAE，並標示質譜偵測到的胜肽。</p>
            <Link className="secondary" href="/structures">開啟 3D 結構</Link>
          </article>
          <article>
            <h3>FragPipe 與 TMT-Integrator</h3>
            <p>匯入 FragPipe 結果，檢查批次效應、比較兩組蛋白，再把偵測到的胜肽標示在 3D 結構上。</p>
            <Link className="secondary" href="/fragpipe">開啟 TMT 分析</Link>
          </article>
          <article>
            <h3>MS3D 體液質譜</h3>
            <p>查看模擬質譜峰與胜肽定位。DEMO 座標為人工建立，不是 AlphaFold 預測。</p>
            <a className="secondary" href={`${BASE_PATH}/legacy/ms3d.html`}>開啟 MS3D</a>
          </article>
        </div>
      </section>
    </>
  )
}
