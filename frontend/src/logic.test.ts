import { describe, expect, it } from 'vitest'
import type { AddressNode } from './api/types'
import { alignSeries, alignedToCsv, appendSample, MAX_AGE_S, type Sample } from './chart'
import { displayEndpoint, formatNumber, formatTimestamp, formatValue, numericValue } from './format'
import { DICTS, translate } from './i18n'
import { ROOT, freeName, newNode, splitNodeId, subtreeIds, suggestNodeId, visibleRows } from './tree'

const node = (over: Partial<AddressNode>): AddressNode => ({
  id: 'x',
  parent_id: null,
  node_class: 'Folder',
  node_id: 'ns=2;s=X',
  browse_name: 'X',
  display_name: '',
  description: '',
  data_type: null,
  access: 'R',
  unit: '',
  source: 'static',
  value: null,
  sim: null,
  ...over,
})

describe('i18n', () => {
  it('has every key in both languages, with the same placeholders', () => {
    const es = DICTS.es
    const en = DICTS.en
    expect(Object.keys(en).sort()).toEqual(Object.keys(es).sort())
    for (const key of Object.keys(es) as (keyof typeof es)[]) {
      const vars = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort()
      expect(vars(en[key]), key).toEqual(vars(es[key]))
      expect(en[key].trim(), key).not.toBe('')
    }
  })

  it('fills placeholders', () => {
    expect(translate('es', 'server.sessionsCount', { n: 3 })).toBe('3 sesiones')
    expect(translate('es', 'server.sessionsCount', { n: 1 })).toBe('1 sesión')
    expect(translate('es', 'server.sessionsCount', { n: 0 })).toBe('0 sesiones')
    expect(translate('en', 'server.sessionsCount', { n: 1 })).toBe('1 session')
    expect(translate('es', 'tree.confirmDelete', { name: 'Temp', n: 1 })).toBe('¿Eliminar Temp?')
    expect(translate('en', 'tree.confirmDelete', { name: 'Planta', n: 4 })).toBe(
      'Delete Planta and everything in it (4 nodes)?',
    )
  })
})

describe('format', () => {
  it('shows timestamps with milliseconds in UTC or local time', () => {
    const iso = '2026-12-18T20:05:03.042Z'
    expect(formatTimestamp(iso, true)).toBe('2026-12-18T20:05:03.042Z')
    const local = formatTimestamp(iso, false)
    expect(local).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:03\.042[+-]\d\d:\d\d$/)
    expect(new Date(local).getTime()).toBe(new Date(iso).getTime())
    expect(formatTimestamp(null, true)).toBe('')
  })

  it('formats values', () => {
    expect(formatNumber(46.03955841064453)).toBe('46.03956')
    expect(formatNumber(12)).toBe('12')
    expect(formatValue(true)).toBe('true')
    expect(formatValue([1, 2.5])).toBe('[1, 2.5]')
    expect(formatValue(null)).toBe('')
    expect(numericValue(false)).toBe(0)
    expect(numericValue('3')).toBeNull()
  })

  it('shows the browser host for a server on all interfaces', () => {
    expect(displayEndpoint('opc.tcp://0.0.0.0:4840/')).toBe(`opc.tcp://${location.hostname}:4840/`)
    expect(displayEndpoint('opc.tcp://10.0.0.5:4840/')).toBe('opc.tcp://10.0.0.5:4840/')
  })
})

describe('tree', () => {
  const plant = node({ id: 'p', node_id: 'ns=2;s=Planta', browse_name: 'Planta' })
  const pump = node({ id: 'b', parent_id: 'p', node_class: 'Object', node_id: 'ns=2;s=Planta.B', browse_name: 'B' })
  const temp = node({ id: 't', parent_id: 'b', node_class: 'Variable', node_id: 'ns=3;i=7', browse_name: 'T' })
  const nodes = [plant, pump, temp]

  it('lists visible rows depth first', () => {
    const all = visibleRows(nodes, new Set([ROOT, 'p', 'b']))
    expect(all.map((r) => [r.node.id, r.depth, r.hasChildren])).toEqual([
      ['p', 1, true],
      ['b', 2, true],
      ['t', 3, false],
    ])
    expect(visibleRows(nodes, new Set([ROOT])).map((r) => r.node.id)).toEqual(['p'])
    expect([...subtreeIds(nodes, 'p')]).toEqual(['p', 'b', 't'])
  })

  it('suggests unique names and NodeIds from the parent', () => {
    expect(freeName([pump], 'B')).toBe('B2')
    expect(suggestNodeId(nodes, pump, 'Caudal')).toBe('ns=2;s=Planta.B.Caudal')
    expect(suggestNodeId(nodes, null, 'Planta')).toBe('ns=2;s=Planta2')
    expect(splitNodeId('ns=3;i=7')).toEqual({ ns: 3, kind: 'i', ident: '7' })
    const v = newNode(nodes, pump, 'Variable', 'Variable')
    expect(v).toMatchObject({ parent_id: 'b', node_id: 'ns=2;s=Planta.B.Variable', data_type: 'Double', access: 'RW' })
  })
})

describe('chart', () => {
  it('aligns series sampled at different instants', () => {
    const a: Sample[] = [
      { t: 1, v: 1 },
      { t: 3, v: 3 },
    ]
    const b: Sample[] = [{ t: 2, v: null }]
    expect(alignSeries([a, b])).toEqual([
      [1, 2, 3],
      [1, undefined, 3],
      [undefined, null, undefined],
    ])
  })

  it('exports CSV with the last value of each series', () => {
    const data = alignSeries([
      [
        { t: 1, v: 1 },
        { t: 3, v: 3 },
      ],
      [{ t: 2, v: 5 }],
    ])
    expect(alignedToCsv(['T', 'P,1'], data)).toBe(
      'time,unix_s,T,"P,1"\n' +
        '1970-01-01T00:00:01.000Z,1.000,1,\n' +
        '1970-01-01T00:00:02.000Z,2.000,1,5\n' +
        '1970-01-01T00:00:03.000Z,3.000,3,5\n',
    )
  })

  it('drops samples older than the history window', () => {
    const buffer: Sample[] = []
    for (let t = 0; t <= MAX_AGE_S + 120; t += 1) appendSample(buffer, { t, v: t })
    // Trimming waits for 60 s of slack, so appending stays cheap.
    expect(buffer[0].t).toBeGreaterThanOrEqual(120 - 60)
    expect(buffer[0].t).toBeGreaterThan(0)
  })
})
