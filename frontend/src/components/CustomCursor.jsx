import { useEffect, useState } from 'react';
import { motion, useMotionValue, useSpring } from 'framer-motion';

export default function CustomCursor() {
  const [enabled, setEnabled] = useState(false);
  const [visible, setVisible] = useState(false);
  const [mode, setMode] = useState('default'); // default | pointer | scrub | hidden
  const [pressed, setPressed] = useState(false);

  const mouseX = useMotionValue(-100);
  const mouseY = useMotionValue(-100);

  // Tight, responsive spring so the pointer tip tracks accurately without lag
  const cursorX = useSpring(mouseX, { stiffness: 1100, damping: 50, mass: 0.2 });
  const cursorY = useSpring(mouseY, { stiffness: 1100, damping: 50, mass: 0.2 });

  useEffect(() => {
    const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
    if (!finePointer) return;
    setEnabled(true);

    function detectMode(target) {
      if (!target || !(target instanceof Element)) return 'default';
      if (target.closest('input, textarea, select, [contenteditable="true"]')) return 'hidden';
      if (target.closest('[data-cursor="scrub"]')) return 'scrub';
      if (target.closest('button, a, label, [role="button"], .cursor-pointer')) return 'pointer';
      return 'default';
    }

    function onMove(e) {
      mouseX.set(e.clientX);
      mouseY.set(e.clientY);
      setVisible(true);
      setMode(detectMode(e.target));
    }

    function onDown() {
      setPressed(true);
    }

    function onUp() {
      setPressed(false);
    }

    function onLeave() {
      setVisible(false);
    }

    window.addEventListener('mousemove', onMove, { passive: true });
    window.addEventListener('mousedown', onDown);
    window.addEventListener('mouseup', onUp);
    document.addEventListener('mouseleave', onLeave);

    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mousedown', onDown);
      window.removeEventListener('mouseup', onUp);
      document.removeEventListener('mouseleave', onLeave);
    };
  }, [mouseX, mouseY]);

  if (!enabled || !visible || mode === 'hidden') return null;

  const isPointer = mode === 'pointer';
  const isScrub = mode === 'scrub';

  return (
    <div className="pointer-events-none fixed inset-0 z-[9999] overflow-hidden">
      <motion.div
        style={{ x: cursorX, y: cursorY }}
        animate={{
          scale: pressed ? 0.84 : isPointer ? 1.14 : 1,
        }}
        transition={{ type: 'spring', stiffness: 520, damping: 28 }}
        className="fixed top-0 left-0 origin-top-left flex items-start gap-1.5"
      >
        {/* Rounded solid pointer arrow matching reference */}
        <svg
          width="24"
          height="26"
          viewBox="0 0 24 26"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="drop-shadow-[0_2px_4px_rgba(30,28,24,0.22)]"
        >
          <path
            d="M3.2 2.4 C2.1 1.8 1.2 2.5 1.4 3.8 L4.1 21.8 C4.3 23.2 6.0 23.7 6.9 22.6 L11.1 17.3 C11.7 16.6 12.6 16.2 13.5 16.2 L20.1 15.9 C21.5 15.8 22.1 14.1 20.9 13.3 L3.2 2.4 Z"
            fill={isPointer || isScrub ? '#C25E28' : '#111111'}
            stroke="#F7F4EE"
            strokeWidth="1.4"
            strokeLinejoin="round"
            style={{ transition: 'fill 140ms ease' }}
          />
        </svg>

        {isScrub && (
          <motion.span
            initial={{ opacity: 0, scale: 0.85 }}
            animate={{ opacity: 1, scale: 1 }}
            className="mt-4 rounded-full bg-[#1E1C18] px-2 py-0.5 font-mono text-[9px] font-semibold tracking-wider text-[#F7F4EE] shadow"
          >
            DRAG
          </motion.span>
        )}
      </motion.div>
    </div>
  );
}
