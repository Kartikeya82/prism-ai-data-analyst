import { useDemo } from '../demo'
import { ChatPanel } from './ChatPanel'
import { Workspace } from './Workspace'

// The two panels of the landing page's preview, driven by one looping clock. A new scene remounts them.
export function Preview() {
  const clock = useDemo()
  return (
    <>
      <Workspace key={clock.index} clock={clock} />
      <ChatPanel clock={clock} />
    </>
  )
}
