import Image from 'next/image'

export const WORKER_NAME = 'Price Intelligence Digital Worker'

export function ProductBrand({ onHome }: { onHome: () => void }) {
  return <button type="button" className="brand" onClick={onHome}>
    <span className="brand-customer">
      <span className="brand-logo"><Image src="/fpt-corporation.png" alt="" width={42} height={26} unoptimized /></span>
      <span>FPT Corporation</span>
    </span>
    <strong>Price Intelligence<br />Digital Worker</strong>
    <small>Phát triển bởi FPT Digital</small>
  </button>
}
