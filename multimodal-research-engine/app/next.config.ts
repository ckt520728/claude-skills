import type { NextConfig } from 'next'

const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? ''

// STATIC_EXPORT=1 會輸出純靜態檔到 out/，供 GitHub Pages 這類沒有 Node.js 的主機使用。
const config: NextConfig = {
  basePath,
  trailingSlash: true,
  output: process.env.STATIC_EXPORT ? 'export' : undefined,
}

export default config
