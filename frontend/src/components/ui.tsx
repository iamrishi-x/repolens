const LANG_COLORS: Record<string, string> = {
  Python: '#3572A5', TypeScript: '#3178c6', JavaScript: '#f1e05a', Go: '#00ADD8', 'C#': '#178600', Java: '#b07219',
  Kotlin: '#A97BFF', Rust: '#dea584', Ruby: '#c0392b', PHP: '#7a86b8', HTML: '#e34c26', CSS: '#8e5cd9', SCSS: '#c6538c',
  Shell: '#89e051', PowerShell: '#5391FE', Vue: '#41b883', Svelte: '#ff3e00', SQL: '#e38c00', C: '#a8b9cc', 'C++': '#f34b7d',
  Swift: '#F05138', Dart: '#00B4AB', Docker: '#4f8fb0', Razor: '#8f6cf0', Scala: '#c22d40', LESS: '#4a78b5',
}

export const langColor = (lang: string | null) => (lang && LANG_COLORS[lang]) || '#6b7280'

export function Badge({ value, title }: { value: string; title?: string }) {
  return <span className={`badge ${value}`} title={title}>{value}</span>
}

export function Stat({ label, value, sub }: { label: string; value: string | number; sub?: string }) {
  return (
    <div className="stat">
      <div className="stat-value">{typeof value === 'number' ? value.toLocaleString() : value}</div>
      <div className="stat-label">{label}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  )
}
