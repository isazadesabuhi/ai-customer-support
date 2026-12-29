const paths = {
  inbox: 'M3 13 6 4h12l3 9v6H3z M3 13h5l2 3h4l2-3h5',
  people:
    'M15 20v-2a6 5 0 0 0-12 0v2 M9 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 1 0 0 7 M16 4a3 3 0 0 1 0 6 M17 14q4 1 4 5',
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  metrics: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  chart: 'M4 20V10m8 10V4m8 16v-7',
  chat: 'M3 5q0-2 2-2h14q2 0 2 2v11q0 2-2 2H9l-6 4z M8 9h8 M8 13h5',
  auto: 'M14 2 4 14h7l-1 8 10-12h-7z',
  menu: 'M3 6h18M3 12h18M3 18h18',
  demo: 'M5 3v18l15-9z',
  exit: 'M10 4H4v16h6 M10 12h11m-5-5 5 5-5 5',
};
export function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      aria-hidden="true"
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
export function Brand() {
  return (
    <div className="brand">
      <svg aria-hidden="true" width="38" height="38" viewBox="0 0 40 40">
        <rect width="40" height="40" fill="currentColor" rx="12" />
        <path d="M8 11h24M17 31V17H8" stroke="white" fill="none" strokeWidth="3.5" />
        <path d="M32 17h-9v9" fill="none" stroke="#a9edd3" strokeWidth="3.5" />
        <circle cx="23" cy="29" r="2.7" fill="#a9edd3" />
      </svg>
      <span>
        Ternwick<small>Circuit Supply</small>
      </span>
    </div>
  );
}
export function Avatar({ name }: { name: string }) {
  const initials = name
    .trim()
    .split(/[.\s_-]+/)
    .slice(0, 2)
    .map((part) => Array.from(part)[0])
    .join('');
  return (
    <span aria-hidden="true" className="avatar" data-tone={(name.codePointAt(0) ?? 0) % 5}>
      {initials}
    </span>
  );
}
