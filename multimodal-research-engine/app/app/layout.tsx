import type { Metadata, Viewport } from 'next'
import Link from 'next/link'
import type { ReactNode } from 'react'
import './globals.css'

export const metadata: Metadata = {
  title: { default: 'ICMOL 2026｜多模態研究引擎', template: '%s｜ICMOL 2026' },
  description: '以合成資料探索多模態研究流程，並互動檢視體液蛋白質標記的 AlphaFold 3D 結構。',
}
export const viewport: Viewport = { themeColor: '#0e2d37' }

const NAV = [
  ['/#engine', '分析案例'],
  ['/structures', '3D 結構'],
  ['/fragpipe', 'FragPipe/TMT'],
] as const

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-Hant">
      <body>
        <header>
          <div className="shell top">
            <Link href="/" className="mark">ICMOL <small>2026</small></Link>
            <nav aria-label="導覽">{NAV.map(([href, label]) => <Link key={href} href={href}>{label}</Link>)}</nav>
          </div>
        </header>
        <main className="shell">
          {children}
          <footer>研究與教學示範，非臨床驗證或個別建議。分析案例沿用原 Python 引擎（版本 cde65da）以合成資料產生的輸出。</footer>
        </main>
      </body>
    </html>
  )
}
