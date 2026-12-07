import { useSearchParams } from 'react-router-dom'
import FolderExplorer from '../components/FolderExplorer'
import { PageHeader, RequireAnalysis } from '../components/ui'
import { useApp } from '../state'

export default function Files() {
  const { analysis } = useApp()
  const [params, setParams] = useSearchParams()
  return (
    <>
      <PageHeader title="Repository Files" subtitle="Everything RepoLens scanned, with detected roles and symbols. File contents are never executed or rendered." />
      <RequireAnalysis>
        {analysis && <FolderExplorer files={analysis.files} selectedPath={params.get('path')} onSelect={(p) => setParams({ path: p })} />}
      </RequireAnalysis>
    </>
  )
}
