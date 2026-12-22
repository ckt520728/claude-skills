import type { Metadata } from 'next'
import { Suspense } from 'react'
import StructuresFromUrl from '@/components/structures/StructuresFromUrl'
import { BASE_PATH } from '@/lib/base-path'
import { getTargets } from '@/lib/structures/targets'

export const metadata: Metadata = { title: '蛋白質 3D 結構' }

// 蛋白目錄每五分鐘向 Supabase 更新一次。靜態輸出時以建置當下的內容為準。
export const revalidate = 300

export default async function StructuresPage() {
  const { targets } = await getTargets()
  return (
    <div className="page">
      <h1>蛋白質 3D 結構</h1>
      <p>查看 AlphaFold DB 預測的單鏈結構。顏色代表模型對每個殘基位置的信心，深藍最可信，橘色最不可信。</p>
      <Suspense fallback={<p role="status">正在載入檢視器…</p>}>
        <StructuresFromUrl targets={targets} />
      </Suspense>
      <section className="source">
        <h2>三個 RA 蛋白的研究來源</h2>
        <p>
          PTX3、FGF19 與 IL-17A 取自 <a href="https://doi.org/10.1186/s13075-026-03880-0">Chen 等人（2026）</a>。研究以 Olink
          Explore 384 比較 42 位類風濕性關節炎患者在 JAK 抑制劑治療前與第 6 個月的血清。升降方向來自 23
          位反應者的群體結果，變化幅度均小於兩倍。
        </p>
        <p>
          該研究以抗體量測蛋白濃度，沒有測定結構。濃度改變不代表構形改變，本頁的 3D 圖也不是患者檢體的實測結構。
          「PAE 推估區段」由程式從 PAE 估計，不能當作實驗確立的結構域邊界。
        </p>
        <p>
          結構來源為 <a href="https://alphafold.ebi.ac.uk/">AlphaFold DB</a>（Google DeepMind 與 EMBL-EBI，
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>），檢視器為開源的{' '}
          <a href="https://molstar.org/">Mol*</a>。前一版的 <a href={`${BASE_PATH}/legacy/ra-structure.html`}>RA 報告</a>仍可查看。
        </p>
      </section>
    </div>
  )
}
