// Addresses used to be /#history. These are the pages that have also moved since.
const moved = { rolling: 'history', overview: 'updates', anchors: 'returns' }

// The page an old address meant, so that saved links still work. Empty when there is none.
export function oldLink(hash) {
  const page = (hash || '').replace(/^#\/?/, '')
  return Object.hasOwn(moved, page) ? moved[page] : page
}
