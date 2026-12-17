import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NoFileChat, NoFileReply } from '../src/components/NoFileChat'
import { Panels } from '../src/components/Panels'
import { SCENES } from '../src/example'

// There is no DOM here, so these render the first frame of each component to HTML.
// Effects do not run, which is what keeps the example's clock at its starting point.
const motion = (reduced: boolean) => vi.stubGlobal('window', { matchMedia: () => ({ matches: reduced }) })
const html = (element: React.ReactElement) => renderToStaticMarkup(element)

// Every figure the example scenes can show, so that a test can look for them.
const exampleNumbers = SCENES.flatMap((scene) => `${scene.headline} ${scene.reply}`.match(/\d[\d,.]*[M%]?/g) ?? []).filter((figure) => figure.length > 1)

afterEach(() => vi.unstubAllGlobals())

describe('the workspace with no file open', () => {
  it('shows the example, labelled as one', () => {
    motion(false)
    const page = html(<Panels live />)
    expect(page).toContain('>Example</h3>')
    expect(page).toContain('Example, not a live answer.')
    expect(page).toContain('It is not your data')
    expect(page).toContain('Load a file, then ask about it.') // the way in stays first
  })

  it('starts the example before any answer, so nothing is presented as a result', () => {
    motion(false)
    const page = html(<Panels live />)
    expect(page).toContain('Waiting for a question')
    for (const scene of SCENES) expect(page).not.toContain(scene.headline)
  })

  it('shows one still, finished frame when reduced motion is asked for', () => {
    motion(true)
    const page = html(<Panels live />)
    expect(page).toContain(SCENES[0].headline)
    expect(page).toContain('Example, not a live answer.')
    expect(page).not.toContain('Waiting for a question')
  })

  it('lets a question be typed, and says plainly that nothing is sent', () => {
    const chat = html(<NoFileChat onOpenUpload={() => {}} onShow={() => {}} />)
    expect(chat).not.toMatch(/<textarea[^>]* disabled[ =>]/)
    expect(chat).toContain('nothing you type here is sent anywhere')
  })

  it('offers each example question as a button', () => {
    const chat = html(<NoFileChat onOpenUpload={() => {}} onShow={() => {}} />)
    for (const scene of SCENES) expect(chat).toContain(`>${scene.question}</button>`)
  })
})

describe('the reply to a question typed before a file is open', () => {
  const reply = html(<NoFileReply onOpenUpload={() => {}} onShow={() => {}} />)

  it('says a file has to be opened first and offers to open one', () => {
    expect(reply).toContain('No file is open')
    expect(reply).toContain('Open a file first')
    expect(reply).toContain('>Open a file</button>')
  })

  it('offers the example questions, worded as examples on a demo file', () => {
    for (const scene of SCENES) expect(reply).toContain(`>${scene.question}</button>`)
    expect(reply).toContain('uses a demo file, not yours')
  })

  it('contains none of the example figures', () => {
    expect(exampleNumbers.length).toBeGreaterThan(4)
    for (const figure of exampleNumbers) expect(reply).not.toContain(figure)
    expect(reply.replace(/<[^>]*>/g, '')).not.toMatch(/\d/) // no digits in what is said
  })
})
