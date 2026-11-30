import { useEffect, useRef } from 'react'

export function ModalOverlay({ children, onMouseDown }) {
  const ref = useRef(null)
  useEffect(() => {
    const overlay = ref.current
    const previousFocus = document.activeElement
    const siblings = []
    for (let ancestor = overlay; ancestor?.parentElement; ancestor = ancestor.parentElement) {
      for (const sibling of ancestor.parentElement.children) {
        if (sibling !== ancestor && !sibling.inert) {
          siblings.push(sibling)
          sibling.inert = true
        }
      }
      if (ancestor.parentElement === document.body) break
    }
    const controls = () => [...overlay.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled), a[href], [tabindex="0"]')].filter(element => element.getClientRects().length)
    controls()[0]?.focus()
    const trapFocus = event => {
      if (event.key !== 'Tab') return
      const items = controls()
      const target = event.shiftKey ? items.at(-1) : items[0]
      if (!overlay.contains(document.activeElement) || (event.shiftKey && document.activeElement === items[0]) || (!event.shiftKey && document.activeElement === items.at(-1))) {
        event.preventDefault()
        target?.focus()
      }
    }
    document.addEventListener('keydown', trapFocus)
    return () => {
      document.removeEventListener('keydown', trapFocus)
      for (const sibling of siblings) sibling.inert = false
      if (previousFocus?.isConnected) previousFocus.focus()
    }
  }, [])
  return <div className="overlay" ref={ref} onMouseDown={onMouseDown}>{children}</div>
}
