export function SiteAddress({ address }: { address: string }) {
  return <dl className="site-location">
    <dt>
      <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7">
        <path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" />
        <circle cx="12" cy="10" r="2.5" />
      </svg>
      <span>Site address</span>
    </dt>
    <dd>{address}</dd>
  </dl>;
}
