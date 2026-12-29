/** A person in an advocate's black coat and white neck bands. */
export default function Avatar({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="avatar-sky" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fde6b0" />
          <stop offset="1" stopColor="#e9a94b" />
        </linearGradient>
        <clipPath id="avatar-circle"><circle cx="24" cy="24" r="24" /></clipPath>
      </defs>
      <g clipPath="url(#avatar-circle)">
        <rect width="48" height="48" fill="url(#avatar-sky)" />
        <path d="M6 50c0-11 8-16 18-16s18 5 18 16z" fill="#0c2034" />
        <path d="M18.5 34.5 24 40l5.5-5.5L27 31h-6z" fill="#fff" />
        <path d="m23.6 38-2.6 8h2.4l1-7zM24.4 38l2.6 8h-2.4l-1-7z" fill="#fff" />
        <path d="M21 27h6v5.5a3 3 0 0 1-6 0z" fill="#b97a52" />
        <ellipse cx="24" cy="21" rx="7.2" ry="8.6" fill="#cf9168" />
        <path d="M16.2 21c-1-8 3-12.4 8-12.4S33 12.800 31.800 21c-.7-3.600-2.300-5.600-4.300-6.500-3 1.700-8.300 1.500-9.800 2.300-.8.900-1.200 2.300-1.500 4.200z" fill="#2a1b17" />
      </g>
    </svg>
  )
}
