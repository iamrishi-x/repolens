import { useEffect, useState } from 'react'

export default function App() {
  const [items, setItems] = useState([])
  useEffect(() => { fetch('/api/items').then((r) => r.json()).then(setItems) }, [])
  return <ul>{items.map((i) => <li key={i.id}>{i.name}</li>)}</ul>
}
