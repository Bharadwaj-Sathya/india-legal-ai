import { afterEach, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import BrowsePage from './BrowsePage'
import ComparePage from './ComparePage'
import LawPage from './LawPage'

const law = (id: string, title: string, short_name: string | null = null) => ({
  id, title, short_name, sections: 2, in_force_from: null, ministry: null, url: null, replaced_by: null,
})
const IPC = law('ipc_1860', 'The Indian Penal Code, 1860', 'IPC')
const BNS = law('bns_2023', 'The Bharatiya Nyaya Sanhita, 2023', 'BNS')

const section = (act: typeof IPC, number: string, text: string, counterpart: unknown = null) => ({
  act: act.id, act_title: act.title, number, title: `Title ${number}`, text, footnote: '', url: null, page: 9,
  previous: null, next: null, counterpart,
})

const REPLIES: Record<string, unknown> = {
  '/laws': [BNS, IPC, law('rti', 'The Right to Information Act, 2005', 'RTI')],
  '/laws/comparisons': [{ old: IPC, new: BNS, pairs: [{ old: '302', new: '103', title: 'Murder' }, { old: '420', new: '318', title: 'Cheating' }] }],
  '/laws/ipc_1860': { ...IPC, contents: [{ number: '302', title: 'Murder' }, { number: '420', title: 'Cheating' }] },
  '/laws/ipc_1860/section?number=302': section(IPC, '302', 'Old murder text'),
  '/laws/ipc_1860/section?number=420': section(IPC, '420', 'Old cheating text', { relation: 'replaced_by', act: BNS.id, act_title: BNS.title, number: '318' }),
  '/laws/bns_2023/section?number=103': section(BNS, '103', 'New murder text'),
  '/laws/bns_2023/section?number=318': section(BNS, '318', 'New cheating text'),
}

function open(path: string) {
  Element.prototype.scrollIntoView = vi.fn()
  Element.prototype.scrollTo = vi.fn()
  vi.stubGlobal('fetch', async (url: string) => {
    const reply = REPLIES[url.split('/api/v1')[1]]
    return new Response(JSON.stringify(reply ?? { detail: 'We do not have this law.' }), { status: reply ? 200 : 404 })
  })
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/browse-laws" element={<BrowsePage />} />
        <Route path="/laws/:id" element={<LawPage />} />
        <Route path="/compare-laws" element={<ComparePage />} />
      </Routes>
    </MemoryRouter>,
  )
}

afterEach(() => vi.unstubAllGlobals())

it('finds a law by its short name', async () => {
  open('/browse-laws')
  await screen.findByText('Right to Information Act, 2005')
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'rti' } })
  await screen.findByText('1 law found')
  expect(screen.queryByText('Indian Penal Code, 1860')).toBeNull()
})

it('opens the first section, then the one clicked, with its replacement', async () => {
  open('/laws/ipc_1860')
  await screen.findByText('Old murder text')
  fireEvent.click(screen.getByRole('button', { name: /420/ }))
  await screen.findByText('Old cheating text')
  expect(screen.getByRole('link', { name: /Section 318 of/ }).getAttribute('href')).toBe('/laws/bns_2023?section=318')
})

it('says so when a law is missing', async () => {
  open('/laws/unknown')
  expect((await screen.findByRole('alert')).textContent).toBe('We do not have this law.')
})

it('shows the old and new section side by side', async () => {
  open('/compare-laws?law=ipc_1860&section=420')
  await screen.findByText('Old cheating text')
  await screen.findByText('New cheating text')
})
