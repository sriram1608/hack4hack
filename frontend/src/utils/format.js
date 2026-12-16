export function formatTime(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '00:00';
  const total = Math.floor(sec);
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
}

const SPEAKER_STYLES = [
  {
    badge: 'bg-[#E5ECF6] text-[#2B508E] border-[#C6D5EB]',
    dot: 'bg-[#2B508E]',
  },
  {
    badge: 'bg-[#E3F0E8] text-[#1F6E43] border-[#B9DEC7]',
    dot: 'bg-[#1F6E43]',
  },
  {
    badge: 'bg-[#F6EBD8] text-[#9A5B13] border-[#E5CCA3]',
    dot: 'bg-[#9A5B13]',
  },
  {
    badge: 'bg-[#EFE8F6] text-[#613D8A] border-[#D8C7EB]',
    dot: 'bg-[#613D8A]',
  },
  {
    badge: 'bg-[#F7E4E4] text-[#A33030] border-[#E7BABA]',
    dot: 'bg-[#A33030]',
  },
];

export function speakerStyle(speakerId) {
  return SPEAKER_STYLES[Math.abs(Number(speakerId) || 0) % SPEAKER_STYLES.length];
}

export function speakerBadgeClass(speakerId) {
  return speakerStyle(speakerId).badge;
}

export function getInitials(name) {
  const parts = (name || 'U').trim().split(/\s+/);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return parts[0].slice(0, 2).toUpperCase();
}
