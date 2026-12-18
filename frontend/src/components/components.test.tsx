import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import type { AddressNode, MonitoredItem } from '../api/types'
import { useStudio } from '../store'
import { ConnectionTree } from './client/ConnectionTree'
import { ItemsTable } from './client/ItemsTable'
import { AddressTree } from './server/AddressTree'
import { FlashValue, SaveBar } from './ui'

const variable: AddressNode = {
  id: 'v1',
  parent_id: null,
  node_class: 'Variable',
  node_id: 'ns=2;s=Temp',
  browse_name: 'Temp',
  display_name: '',
  description: '',
  data_type: 'Float',
  access: 'RW',
  unit: '°C',
  source: 'static',
  value: 21.5,
  sim: null,
}

const item: MonitoredItem = {
  id: 'i1',
  connection_id: 'local',
  node_id: 'ns=2;s=Nope',
  display_name: 'Nope',
  sampling_interval_ms: 500,
  data_type: null,
  value: null,
  status: { code: 0x80340000, name: 'BadNodeIdUnknown', doc: 'The node id refers to a node that does not exist.', severity: 'bad' },
  source_timestamp: null,
  server_timestamp: null,
  t: null,
}

beforeEach(() => {
  useStudio.setState({
    prefs: { theme: 'light', lang: 'es', utc: true },
    nodes: [],
    values: {},
    profiles: [],
    connections: {},
    items: [],
    plotted: [],
    selectedNode: null,
  })
})

describe('AddressTree', () => {
  it('shows variables with their DataType, access and live value', () => {
    useStudio.setState({ nodes: [variable], values: { v1: 21.5 } })
    render(<AddressTree />)
    expect(screen.getByText('Objects')).toBeInTheDocument()
    expect(screen.getByText('Temp')).toBeInTheDocument()
    expect(screen.getByText('Float')).toBeInTheDocument()
    expect(screen.getByText('RW')).toBeInTheDocument()
    expect(screen.getByText('21.5')).toBeInTheDocument()
  })

  it('opens a context menu with shortcuts', () => {
    useStudio.setState({ nodes: [variable] })
    render(<AddressTree />)
    fireEvent.contextMenu(screen.getByText('Temp'))
    const menu = screen.getByRole('menu')
    expect(menu).toHaveTextContent('Renombrar')
    expect(menu).toHaveTextContent('F2')
    expect(menu).toHaveTextContent('Supr')
    // A variable cannot contain other nodes.
    expect(screen.getByRole('menuitem', { name: /Agregar carpeta/ })).toBeDisabled()
    expect(screen.getByRole('menuitem', { name: /Suscribir/ })).toBeEnabled()
    expect(useStudio.getState().selectedNode).toBe('v1')
  })

  it('starts empty with a useful message', () => {
    render(<AddressTree />)
    expect(screen.getByText(/El address space está vacío/)).toBeInTheDocument()
  })
})

describe('ConnectionTree', () => {
  it('has a useful empty state', () => {
    render(<ConnectionTree />)
    expect(screen.getByText('Sin conexiones. Agrega un endpoint (opc.tcp://host:4840)')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Agregar conexión/ }).length).toBeGreaterThan(0)
    expect(screen.getAllByRole('button', { name: /servidor local/ }).length).toBeGreaterThan(0)
  })

  it('is in English when asked', () => {
    useStudio.setState({ prefs: { theme: 'light', lang: 'en', utc: true } })
    render(<ConnectionTree />)
    expect(screen.getByText('No connections. Add an endpoint (opc.tcp://host:4840)')).toBeInTheDocument()
  })
})

describe('ItemsTable', () => {
  it('shows the StatusCode as a chip with its description', () => {
    useStudio.setState({ items: [item] })
    render(<ItemsTable />)
    const chip = screen.getByText('BadNodeIdUnknown')
    expect(chip).toHaveClass('chip-bad')
    expect(chip.getAttribute('title')).toContain('0x80340000')
    expect(chip.getAttribute('title')).toContain('does not exist')
    // Nothing to plot without a number.
    expect(screen.getByRole('checkbox')).toBeDisabled()
  })
})

describe('FlashValue', () => {
  it('flashes only when the value changes', () => {
    const { rerender, container } = render(<FlashValue value={1} />)
    expect(container.querySelector('.flash')).toBeNull()
    rerender(<FlashValue value={1} />)
    expect(container.querySelector('.flash')).toBeNull()
    rerender(<FlashValue value={2} />)
    expect(container.querySelector('.flash')).not.toBeNull()
  })
})

describe('SaveBar', () => {
  const noop = () => undefined
  it('is disabled with nothing to save, and says what is going on', () => {
    const { rerender } = render(<SaveBar dirty={false} saving={false} saved={false} onSave={noop} onDiscard={noop} />)
    expect(screen.getByRole('button', { name: /Guardar/ })).toBeDisabled()
    expect(screen.getByRole('status')).toBeEmptyDOMElement()
    rerender(<SaveBar dirty saving={false} saved={false} onSave={noop} onDiscard={noop} />)
    expect(screen.getByRole('button', { name: /Guardar/ })).toBeEnabled()
    expect(screen.getByRole('status')).toHaveTextContent('Cambios sin guardar')
    rerender(<SaveBar dirty saving saved={false} onSave={noop} onDiscard={noop} />)
    expect(screen.getByRole('button', { name: /Guardando/ })).toBeDisabled()
    rerender(<SaveBar dirty={false} saving={false} saved onSave={noop} onDiscard={noop} />)
    expect(screen.getByRole('status')).toHaveTextContent('Guardado')
    expect(screen.getByRole('button', { name: /Guardar/ })).toBeDisabled()
  })
})
