import Link from 'next/link'
import { ChartNoAxesCombined, ClipboardList } from 'lucide-react'

export function WorkspaceNav({ active }: { active: 'analysis' | 'procurement' }) {
  return <nav className="workspace-nav" aria-label="Chuyển không gian làm việc">
    <Link href="/" aria-current={active === 'analysis' ? 'page' : undefined}>
      <ChartNoAxesCombined size={16} aria-hidden="true" />Phân tích mua sắm
    </Link>
    <Link href="/procurement" aria-current={active === 'procurement' ? 'page' : undefined}>
      <ClipboardList size={16} aria-hidden="true" />Kiểm tra báo giá
    </Link>
  </nav>
}
