'use client'

import { MAQualityAssessment } from 'molstar/lib/extensions/model-archive/quality-assessment/behavior.js'
import { Structure, StructureElement, StructureProperties } from 'molstar/lib/mol-model/structure.js'
import { StateSelection } from 'molstar/lib/mol-state/index.js'
import { PluginStateObject } from 'molstar/lib/mol-plugin-state/objects.js'
import { clearStructureOverpaint, setStructureOverpaint } from 'molstar/lib/mol-plugin-state/helpers/structure-overpaint.js'
import { Vec3 } from 'molstar/lib/mol-math/linear-algebra.js'
import { PluginContext } from 'molstar/lib/mol-plugin/context.js'
import { DefaultPluginSpec, PluginSpec } from 'molstar/lib/mol-plugin/spec.js'
import { Color } from 'molstar/lib/mol-util/color/index.js'
import { useEffect, useImperativeHandle, useRef, useState, type Ref } from 'react'
import type { Range } from '@/lib/structures/types'

export type Shape = 'cartoon' | 'sticks' | 'surface'
export type Coloring = 'plddt' | 'secondary' | 'sequence'
export type Mark = Range & { color: string }

export type CanvasHandle = {
  reset(): void
  zoom(factor: number): void
  image(): Promise<string>
}

type Props = {
  ref?: Ref<CanvasHandle>
  id: string
  cif: string
  shape: Shape
  coloring: Coloring
  region: Range | null
  marks: Mark[]
  spin: boolean
  cursor: number | null
  onHover(position: number | null): void
}

const THEMES = { plddt: 'plddt-confidence', secondary: 'secondary-structure', sequence: 'sequence-id' } as const

const residues = (structure: Structure, { start, end }: Range) =>
  StructureElement.Schema.toLoci(structure, { beg_label_seq_id: start, end_label_seq_id: end })

async function createPlugin(host: HTMLDivElement) {
  const spec = DefaultPluginSpec()
  const plugin = new PluginContext({
    ...spec,
    behaviors: [...spec.behaviors, PluginSpec.Behavior(MAQualityAssessment, { autoAttach: true, showTooltip: false })],
  })
  await plugin.init()
  const canvas = document.createElement('canvas')
  host.replaceChildren(canvas)
  if (!(await plugin.initViewerAsync(canvas, host))) {
    plugin.dispose()
    throw new Error('這個瀏覽器無法啟用 WebGL，請改用最新版 Chrome 或 Edge，並確認已開啟硬體加速')
  }
  plugin.canvas3d!.setProps({
    renderer: { backgroundColor: Color(0xffffff) },
    camera: { helper: { axes: { name: 'off', params: {} } } },
    cameraFog: { name: 'on', params: { intensity: 18 } },
  })
  return plugin
}

const structures = (plugin: PluginContext) =>
  plugin.state.data.select(StateSelection.Generators.rootsOfType(PluginStateObject.Molecule.Structure))
    .flatMap(cell => cell.obj?.data ?? [])

/** Mol* 預設以外接球取景，長形蛋白會顯得很小。這裡把長軸轉為水平，再依實際投影範圍填滿畫面。 */
function fit(plugin: PluginContext, region: Range | null, duration: number) {
  const { camera, input } = plugin.canvas3d!
  const [structure] = structures(plugin)
  if (!structure) return
  const loci = region ? residues(structure, region) : Structure.toStructureElementLoci(structure)
  const { dirA, dirB } = StructureElement.Loci.getPrincipalAxes(loci).boxAxes
  const right = Vec3.normalize(Vec3(), dirA)
  const top = Vec3.normalize(Vec3(), dirB)
  const back = Vec3.cross(Vec3(), right, top)

  const axes = [right, top, back]
  const low = [Infinity, Infinity, Infinity]
  const high = [-Infinity, -Infinity, -Infinity]
  const points: number[][] = []
  const atom = Vec3()
  StructureElement.Loci.forEachLocation(loci, location => {
    location.unit.conformation.position(location.element, atom)
    const point = axes.map(axis => Vec3.dot(atom, axis))
    point.forEach((v, i) => { low[i] = Math.min(low[i], v); high[i] = Math.max(high[i], v) })
    points.push(point)
  })
  if (!points.length) return

  const center = low.map((v, i) => (v + high[i]) / 2)
  const slopeY = Math.tan(camera.state.fov / 2)
  const slopeX = slopeY * (input.width / input.height || 1)
  const margin = 4
  const distance = Math.max(...points.map(([x, y, z]) => z - center[2] + Math.max(
    (Math.abs(x - center[0]) + margin) / slopeX, (Math.abs(y - center[1]) + margin) / slopeY)))
  // 裁切範圍以外接半徑計算，旋轉時才不會切到結構。
  const radius = Math.hypot(...low.map((v, i) => (high[i] - v) / 2)) + margin
  const target = Vec3()
  axes.forEach((axis, i) => Vec3.scaleAndAdd(target, target, axis, center[i]))
  plugin.canvas3d!.requestCameraReset({
    durationMs: duration,
    snapshot: { target, position: Vec3.scaleAndAdd(Vec3(), target, back, distance), up: top, radius, radiusMax: radius },
  })
}

/** Mol* 是 AlphaFold DB 網站採用的檢視器。這個元件只負責畫圖，資料與控制項由外層管理。 */
export default function MolstarCanvas(props: Props) {
  const { ref, id, cif, shape, coloring, region, marks, spin, cursor, onHover } = props
  const host = useRef<HTMLDivElement>(null)
  const hover = useRef(onHover)
  const [plugin, setPlugin] = useState<PluginContext | null>(null)
  const [drawn, setDrawn] = useState(0)
  const [error, setError] = useState('')
  // Mol* 的狀態更新是非同步的，依序執行才不會互相覆蓋。
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const shown = useRef('')

  useEffect(() => { hover.current = onHover }, [onHover])

  const enqueue = (task: () => Promise<unknown>) => {
    queue.current = queue.current.then(task).catch(e => {
      console.error(e)
      setError('3D 圖繪製失敗，請重新整理頁面')
    })
  }

  useEffect(() => {
    let live = true
    let created: PluginContext | undefined
    createPlugin(host.current!).then(p => {
      if (!live) return p.dispose()
      created = p
      p.behaviors.interaction.hover.subscribe(({ current }) => {
        const at = StructureElement.Loci.is(current.loci) && StructureElement.Loci.getFirstLocation(current.loci)
        hover.current(at ? StructureProperties.residue.label_seq_id(at) : null)
      })
      setPlugin(p)
    }, e => { if (live) setError(e.message) })
    return () => {
      live = false
      created?.dispose()
      setPlugin(null)
    }
  }, [])

  const start = region?.start
  const end = region?.end
  useEffect(() => {
    if (!plugin) return
    let live = true
    enqueue(async () => {
      if (!live) return
      const view = `${id}:${start}:${end}`
      const keepCamera = shown.current === view
      const camera = keepCamera ? plugin.canvas3d!.camera.getSnapshot() : undefined
      await plugin.dataTransaction(async () => {
        await plugin.clear()
        const { data, structure: builder } = plugin.builders
        const raw = await data.rawData({ data: cif, label: id })
        const model = await builder.createModel(await builder.parseTrajectory(raw, 'mmcif'))
        const structure = await builder.createStructure(model)
        const component = start != null && end != null
          ? await builder.tryCreateComponentFromExpression(
              structure, StructureElement.Schema.toExpression({ beg_label_seq_id: start, end_label_seq_id: end }), 'region')
          : await builder.tryCreateComponentStatic(structure, 'polymer')
        if (!component) throw new Error('結構沒有可繪製的殘基')
        const color = THEMES[coloring] as 'sequence-id'
        const add = builder.representation
        if (shape === 'surface') {
          await add.addRepresentation(component, { type: 'cartoon', color })
          await add.addRepresentation(component, { type: 'gaussian-surface', color, typeParams: { alpha: 0.45 } })
        } else if (shape === 'sticks') {
          await add.addRepresentation(component, { type: 'cartoon', color, typeParams: { alpha: 0.35 } })
          await add.addRepresentation(component, { type: 'ball-and-stick', color, typeParams: { sizeFactor: 0.16 } })
        } else {
          await add.addRepresentation(component, { type: 'cartoon', color, typeParams: { quality: 'high' } })
        }
      })
      shown.current = view
      if (camera) plugin.canvas3d!.requestCameraReset({ snapshot: camera, durationMs: 0 })
      else fit(plugin, start != null && end != null ? { start, end } : null, 0)
      if (live) setDrawn(n => n + 1)
    })
    return () => { live = false }
  }, [plugin, id, cif, shape, coloring, start, end])

  useEffect(() => {
    if (!plugin || !drawn) return
    let live = true
    enqueue(async () => {
      if (!live) return
      const components = plugin.managers.structure.hierarchy.current.structures.flatMap(s => s.components)
      await clearStructureOverpaint(plugin, components)
      for (const mark of marks) {
        await setStructureOverpaint(plugin, components, Color.fromHexStyle(mark.color), async s => residues(s, mark))
      }
    })
    return () => { live = false }
  }, [plugin, drawn, marks])

  useEffect(() => {
    plugin?.canvas3d?.setProps({
      trackball: { animate: spin ? { name: 'spin', params: { speed: 0.12, axis: [0, 1, 0] } } : { name: 'off', params: {} } },
    })
  }, [plugin, spin])

  useEffect(() => {
    if (!plugin || !drawn) return
    const highlights = plugin.managers.interactivity.lociHighlights
    if (cursor == null) return highlights.clearHighlights()
    const [structure] = structures(plugin)
    if (structure) highlights.highlightOnly({ loci: residues(structure, { start: cursor, end: cursor }) })
  }, [plugin, drawn, cursor])

  useImperativeHandle(ref, () => ({
    reset: () => { if (plugin) fit(plugin, region, 250) },
    zoom: factor => {
      const camera = plugin?.canvas3d?.camera
      if (!camera) return
      const { position, target } = camera.getSnapshot()
      const moved = position.map((v, i) => target[i] + (v - target[i]) / factor)
      camera.setState({ position: moved as unknown as typeof position }, 150)
    },
    image: async () => {
      if (!plugin?.helpers.viewportScreenshot) throw new Error('3D 圖尚未就緒')
      return plugin.helpers.viewportScreenshot.getImageDataUri()
    },
  }), [plugin, region])

  return (
    <>
      <div ref={host} style={{ position: 'absolute', inset: 0 }} data-drawn={drawn} />
      {error && <p role="alert" style={{ position: 'absolute', inset: 0, margin: 0, padding: 24, background: '#fff' }}>{error}</p>}
    </>
  )
}
