import { useEffect, useState } from 'react'

/** True for two seconds after ``mark()``: the "Saved" confirmation. */
export function useSavedFlag(): [boolean, () => void, () => void] {
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    if (!saved) return
    const timer = setTimeout(() => setSaved(false), 2000)
    return () => clearTimeout(timer)
  }, [saved])
  return [saved, () => setSaved(true), () => setSaved(false)]
}
