# RepoLens Build Checklist

Update this checklist as work is verified. Do not check an item merely because code was written; run or inspect it.

## Foundation
- [ ] Workspace inspected; unrelated files preserved
- [ ] `BUILD_PROGRESS.md` created
- [ ] Frontend starts
- [ ] Backend starts
- [ ] Health endpoint works
- [ ] Navigation and app shell work
- [ ] Empty workspace onboarding works

## Repository scanning
- [ ] Explicit repository root selection
- [ ] Path traversal blocked
- [ ] Symlink escape blocked
- [ ] Ignore rules work
- [ ] Secret files excluded
- [ ] Binary/oversized files skipped
- [ ] Language detection works
- [ ] Framework detection works
- [ ] Results persisted
- [ ] Progress and partial failures shown

## Understanding
- [ ] File explorer
- [ ] Module extraction
- [ ] API extraction
- [ ] Dependency relationships with evidence
- [ ] Confidence labels
- [ ] Architecture graph
- [ ] Mermaid generation
- [ ] Dependency explorer
- [ ] Static execution flow labelled correctly

## Documentation
- [ ] README generated
- [ ] Architecture guide generated
- [ ] Installation guide grounded in manifests
- [ ] API reference generated
- [ ] Markdown editor works
- [ ] Preview works
- [ ] Save works
- [ ] Export works
- [ ] Source files are never overwritten

## AI
- [ ] Provider abstraction
- [ ] Mock provider works
- [ ] Fable adapter follows verified contract
- [ ] Secrets stay server-side
- [ ] Retrieval uses relevant snippets
- [ ] Answers include source references
- [ ] Provider errors handled

## Quality
- [ ] Dashboard uses actual data
- [ ] All navigation routes work
- [ ] No fake buttons
- [ ] Loading/empty/error states
- [ ] Responsive layout
- [ ] Keyboard/accessibility basics
- [ ] Backend tests pass
- [ ] Frontend tests/build pass
- [ ] Security checks pass
- [ ] README commands verified
- [ ] Final QA prompt completed
