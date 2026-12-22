'use client'

import { useSearchParams } from 'next/navigation'
import { useState } from 'react'
import { normalizeAccession } from '@/lib/structures/afdb'
import type { Target } from '@/lib/structures/types'
import StructureExplorer from './StructureExplorer'

/** 讀取 ?acc= 與 ?peptides=。只取進入頁面時的值，之後切換蛋白由檢視器自行更新網址。 */
export default function StructuresFromUrl({ targets }: { targets: Target[] }) {
  const params = useSearchParams()
  const [initial] = useState(() => ({
    accession: normalizeAccession(params.get('acc') ?? '') ?? targets[0].accession,
    peptides: params.get('peptides') ?? '',
  }))
  return <StructureExplorer targets={targets} initialAccession={initial.accession} initialPeptides={initial.peptides} />
}
