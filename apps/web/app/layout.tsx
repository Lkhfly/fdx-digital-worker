import type { Metadata } from 'next'
import { WORKER_NAME } from '../components/product-brand'
import '@fontsource/be-vietnam-pro/latin-400.css'
import '@fontsource/be-vietnam-pro/latin-500.css'
import '@fontsource/be-vietnam-pro/latin-600.css'
import '@fontsource/be-vietnam-pro/latin-700.css'
import '@fontsource/be-vietnam-pro/vietnamese-400.css'
import '@fontsource/be-vietnam-pro/vietnamese-500.css'
import '@fontsource/be-vietnam-pro/vietnamese-600.css'
import '@fontsource/be-vietnam-pro/vietnamese-700.css'
import './globals.css'

export const metadata: Metadata = {
  title: WORKER_NAME + ' · FPT Corporation',
  description: 'Phân tích giá và đối chiếu mua sắm cho FPT Corporation. Phát triển bởi FPT Digital.',
  icons: { icon: '/fpt-corporation.png' },
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="vi"><body>{children}</body></html>
}
