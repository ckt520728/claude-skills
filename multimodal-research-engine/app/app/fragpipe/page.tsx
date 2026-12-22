import type { Metadata } from "next";
import FragPipeTool from "@/components/fragpipe/FragPipeTool";
import s from "@/components/fragpipe/fragpipe.module.css";

export const metadata: Metadata = {
  title: "FragPipe／TMT 蛋白質體分析",
  description: "匯入 FragPipe 與 TMT-Integrator 結果，檢查品質、比較組別並連到 3D 結構。",
};

export default function Page() {
  return (
    <>
      <section className="section">
        <p className="label">FragPipe · TMT-Integrator</p>
        <h1>TMT 蛋白質體分析</h1>
        <p>匯入 FragPipe 的結果，檢查批次效應、比較兩組蛋白，再到 3D 結構查看。研究與教學用途，不供臨床判斷。</p>
      </section>
      <FragPipeTool />
      <section className={`section ${s.guide}`}>
        <h2>怎麼取得這些檔案</h2>
        <details open><summary>用 FragPipe 產生 TMT 報表</summary>
          <ol>
            <li>到 <a href="https://fragpipe.nesvilab.org/">FragPipe 官網</a>下載並安裝。MSFragger 與 IonQuant 需依官網說明取得授權。</li>
            <li>把每個 plex 的質譜檔放在各自的資料夾，並放入一個 <code>annotation.txt</code>，每行寫通道與樣本名：
              <pre>{"126 Tumor_1\n127N Normal_1\n127C Tumor_2\n…\n131N pool1"}</pre></li>
            <li>在 Workflow 頁選擇符合試劑的流程，例如 TMT10，按 Add folder recursively 加入檔案，再按 By parent directory 設定實驗名稱。</li>
            <li>在 Database 頁下載人類蛋白資料庫。</li>
            <li>在 Quant 頁的 DDA Isobaric 確認通道對照。有橋接樣本時，Define reference 選 Reference sample，並填入樣本名共同的字，例如 pool。沒有橋接樣本就選 Virtual。</li>
            <li>在 Run 頁設定輸出資料夾並執行。完成後回到本頁，按「選擇整個結果資料夾」。</li>
          </ol>
        </details>
        <details><summary>各軟體負責什麼</summary>
          <ol>
            <li><b>MSFragger</b>：把質譜圖比對到胜肽序列。MSFragger-PD 是它在 Proteome Discoverer 內的版本。</li>
            <li><b>MSBooster 與 Percolator</b>：用深度學習與機器學習重新評分。</li>
            <li><b>Philosopher</b>：推論蛋白並控制偽發現率。</li>
            <li><b>IonQuant</b>：取出前驅離子與報告離子強度，寫入 <code>psm.tsv</code>。</li>
            <li><b>TMT-Integrator</b>：以七個步驟合併多個 plex，寫出 <code>tmt-report</code>。</li>
          </ol>
        </details>
        <details><summary>這一頁與官方程式的差異</summary>
          <ol>
            <li>重新彙整功能是獨立撰寫的教學版，尚未用官方程式的實際輸出驗證。論文請引用 FragPipe 的報表。</li>
            <li>跨 plex 的參考強度採各 plex 平均，比值不受影響，豐度值可能與官方略有不同。</li>
            <li>兩組比較使用 t 檢定。FragPipe-Analyst 使用 limma，樣本很少時兩者的 p 值會不同。</li>
            <li>單點位報表沒有整合跨樣本的位點定位資訊，重要位點請回頭檢查質譜圖。</li>
          </ol>
        </details>
        <p>參考：Chang 等，<a href="https://doi.org/10.1038/s41467-026-70118-7">Nature Communications 2026；17:4010</a>；<a href="https://fragpipe.nesvilab.org/docs/tutorial_tmt.html">FragPipe TMT 教學</a>；<a href="https://fragpipe.nesvilab.org/docs/tutorial_fragpipe_outputs.html">輸出檔說明</a>。</p>
      </section>
    </>
  );
}
