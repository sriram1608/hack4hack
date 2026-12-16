import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Pause, Play, RotateCcw, RotateCw, Volume2 } from 'lucide-react';
import { formatTime, speakerBadgeClass } from '../utils/format';

const BAR_COUNT = 120;

export default function AudioPlayerBar({
  audioRef,
  audioUrl,
  isPlaying,
  currentTime,
  duration,
  playbackRate,
  activeUtterance,
  utterances,
  isScrolled,
  onPlayStateChange,
  onTimeSync,
  onDurationChange,
  onTogglePlay,
  onSeek,
  onChangeRate,
}) {
  const [scrubPct, setScrubPct] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isHovered, setIsHovered] = useState(false);
  const [animTick, setAnimTick] = useState(0);
  const trackRef = useRef(null);

  const isExpanded = !isScrolled || isHovered || isDragging;

  // 60fps playhead & live waveform animation while playing
  useEffect(() => {
    if (!isPlaying) return;
    let rafId;
    let frame = 0;
    const loop = () => {
      const el = audioRef.current;
      if (el && !el.paused) {
        onTimeSync(el.currentTime || 0);
        frame += 1;
        if (frame % 4 === 0) setAnimTick((t) => (t + 1) % 1000);
      }
      rafId = requestAnimationFrame(loop);
    };
    rafId = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(rafId);
  }, [isPlaying, audioRef, onTimeSync]);

  const bars = useMemo(() => {
    const dur = duration > 0 ? duration : 1;
    const arr = new Array(BAR_COUNT).fill(0.18);
    if (utterances && utterances.length > 0) {
      for (let i = 0; i < BAR_COUNT; i++) {
        const segStart = (i / BAR_COUNT) * dur;
        const segEnd = ((i + 1) / BAR_COUNT) * dur;
        const overlap = utterances.find((u) => u.end_sec >= segStart && u.start_sec <= segEnd);
        if (overlap) {
          const seed = ((i * 37 + overlap.seq * 13) % 45) / 100;
          arr[i] = Math.min(0.95, 0.40 + seed + (overlap.confidence || 0.8) * 0.14);
        } else {
          arr[i] = 0.14 + ((i * 19) % 10) / 100;
        }
      }
    }
    return arr;
  }, [utterances, duration]);

  useEffect(() => {
    function onKeyDown(e) {
      const tag = document.activeElement?.tagName?.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
      if (e.code === 'Space') {
        e.preventDefault();
        onTogglePlay();
      } else if (e.code === 'ArrowLeft') {
        e.preventDefault();
        onSeek(Math.max(0, currentTime - 5));
      } else if (e.code === 'ArrowRight') {
        e.preventDefault();
        onSeek(Math.min(duration || 0, currentTime + 5));
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [currentTime, duration, onTogglePlay, onSeek]);

  function getPctFromEvent(clientX) {
    if (!trackRef.current) return 0;
    const rect = trackRef.current.getBoundingClientRect();
    return Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100));
  }

  function handlePointerDown(e) {
    if (!duration) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    setIsDragging(true);
    const p = getPctFromEvent(e.clientX);
    setScrubPct(p);
    onSeek((p / 100) * duration);
  }

  function handlePointerMove(e) {
    if (!duration) return;
    const p = getPctFromEvent(e.clientX);
    setScrubPct(p);
    if (isDragging) {
      onSeek((p / 100) * duration);
    }
  }

  function handlePointerUp(e) {
    if (isDragging) {
      e.currentTarget.releasePointerCapture(e.pointerId);
      setIsDragging(false);
    }
  }

  const pct = duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0;
  const activeBarIdx = Math.floor((pct / 100) * BAR_COUNT);

  return (
    <div className="pointer-events-none absolute bottom-4 inset-x-0 z-20 px-5 flex justify-center">
      <audio
        ref={audioRef}
        src={audioUrl}
        preload="metadata"
        onLoadedMetadata={(e) => onDurationChange(e.currentTarget.duration || 0)}
        onTimeUpdate={(e) => onTimeSync(e.currentTarget.currentTime || 0)}
        onPlay={() => onPlayStateChange(true)}
        onPause={() => onPlayStateChange(false)}
        onEnded={() => onPlayStateChange(false)}
      />

      <motion.div
        layout
        onMouseEnter={() => setIsHovered(true)}
        onMouseLeave={() => setIsHovered(false)}
        transition={{ type: 'spring', stiffness: 360, damping: 30 }}
        className={`pointer-events-auto border border-[#D8D1C3] bg-[#F7F4EE]/95 backdrop-blur-2xl shadow-xl shadow-[#1E1C18]/12 ${
          isExpanded
            ? 'w-full max-w-5xl rounded-2xl px-4 py-3 space-y-2'
            : 'rounded-full px-3.5 py-2'
        }`}
      >
        <AnimatePresence mode="wait" initial={false}>
          {!isExpanded ? (
            <motion.div
              key="mini-player"
              initial={{ opacity: 0, scale: 0.92 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.92 }}
              transition={{ duration: 0.14 }}
              className="flex items-center gap-2.5"
            >
              <button
                onClick={onTogglePlay}
                disabled={!audioUrl}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#C25E28] text-[#F7F4EE] shadow-xs hover:bg-[#A84D1D] cursor-pointer"
              >
                {isPlaying ? <Pause className="h-3.5 w-3.5 fill-current" /> : <Play className="h-3.5 w-3.5 fill-current ml-0.5" />}
              </button>

              <div className="font-mono text-[11px] tabular-nums pr-1">
                <span className="text-[#9E4414] font-semibold">{formatTime(currentTime)}</span>
                <span className="text-[#8A8377]"> / {formatTime(duration)}</span>
              </div>

              <div className="flex items-end gap-0.5 h-3.5 pr-1">
                {[0.5, 0.9, 0.65].map((h, i) => (
                  <motion.span
                    key={i}
                    animate={isPlaying ? { scaleY: [0.35, 1, 0.45] } : { scaleY: 0.4 }}
                    transition={
                      isPlaying
                        ? { repeat: Infinity, duration: 0.6 + i * 0.15, ease: 'easeInOut' }
                        : { duration: 0.2 }
                    }
                    style={{ height: `${h * 100}%`, originY: 1 }}
                    className="w-0.5 rounded-full bg-[#C25E28]"
                  />
                ))}
              </div>
            </motion.div>
          ) : (
            <motion.div
              key="full-player"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.15 }}
              className="space-y-2"
            >
              <div className="flex items-center justify-between gap-3 text-xs min-h-5">
                <div className="flex items-center gap-2 min-w-0 flex-1">
                  <Volume2 className={`h-3.5 w-3.5 shrink-0 ${isPlaying ? 'text-[#C25E28] animate-pulse' : 'text-[#8A8377]'}`} />
                  {activeUtterance ? (
                    <div className="flex items-center gap-2 min-w-0">
                      <span className={`shrink-0 rounded-md border px-1.5 py-0.5 text-[10px] font-medium ${speakerBadgeClass(activeUtterance.speaker_id)}`}>
                        {activeUtterance.speaker_name}
                      </span>
                      <span className="truncate text-[#1E1C18] font-medium">&ldquo;{activeUtterance.text}&rdquo;</span>
                    </div>
                  ) : (
                    <span className="text-[#5C574E] truncate">
                      Drag along the waveform to scrub, or click any Play timestamp above
                    </span>
                  )}
                </div>

                <div className="hidden sm:flex items-center gap-1 rounded-full border border-[#D8D1C3] bg-[#EFECE6] p-0.5 shrink-0">
                  {[1, 1.25, 1.5, 2].map((rate) => (
                    <button
                      key={rate}
                      onClick={() => onChangeRate(rate)}
                      className={`rounded-full px-2 py-0.5 font-mono text-[10px] transition cursor-pointer ${
                        playbackRate === rate
                          ? 'bg-[#C25E28] text-[#F7F4EE] font-semibold'
                          : 'text-[#5C574E] hover:text-[#1E1C18]'
                      }`}
                    >
                      {rate}x
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-3">
                <div className="flex items-center gap-1 shrink-0">
                  <motion.button
                    whileTap={{ scale: 0.9 }}
                    onClick={() => onSeek(Math.max(0, currentTime - 5))}
                    disabled={!audioUrl}
                    title="Back 5s"
                    className="flex h-8 w-8 items-center justify-center rounded-full text-[#5C574E] hover:bg-[#E6E1D6] hover:text-[#1E1C18] transition cursor-pointer"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </motion.button>

                  <motion.button
                    whileHover={{ scale: 1.05 }}
                    whileTap={{ scale: 0.92 }}
                    onClick={onTogglePlay}
                    disabled={!audioUrl}
                    title={isPlaying ? 'Pause (Space)' : 'Play (Space)'}
                    className="flex h-9 w-9 items-center justify-center rounded-full bg-[#C25E28] text-[#F7F4EE] shadow-sm shadow-[#C25E28]/25 hover:bg-[#A84D1D] cursor-pointer"
                  >
                    {isPlaying ? <Pause className="h-4 w-4 fill-current" /> : <Play className="h-4 w-4 fill-current ml-0.5" />}
                  </motion.button>

                  <motion.button
                    whileTap={{ scale: 0.9 }}
                    onClick={() => onSeek(Math.min(duration || 0, currentTime + 5))}
                    disabled={!audioUrl}
                    title="Forward 5s"
                    className="flex h-8 w-8 items-center justify-center rounded-full text-[#5C574E] hover:bg-[#E6E1D6] hover:text-[#1E1C18] transition cursor-pointer"
                  >
                    <RotateCw className="h-3.5 w-3.5" />
                  </motion.button>
                </div>

                <div className="w-24 shrink-0 font-mono text-[11px] tabular-nums">
                  <span className="text-[#9E4414] font-semibold">{formatTime(currentTime)}</span>
                  <span className="text-[#8A8377]"> / </span>
                  <span className="text-[#5C574E]">{formatTime(duration)}</span>
                </div>

                <div
                  ref={trackRef}
                  data-cursor="scrub"
                  onPointerDown={handlePointerDown}
                  onPointerMove={handlePointerMove}
                  onPointerUp={handlePointerUp}
                  onPointerLeave={() => {
                    if (!isDragging) setScrubPct(null);
                  }}
                  className="relative flex-1 h-9 flex items-center gap-[2px] rounded-xl bg-[#E6E1D6] border border-[#D8D1C3] px-2 cursor-ew-resize select-none touch-none group"
                >
                  {bars.map((height, idx) => {
                    const barPct = ((idx + 0.5) / BAR_COUNT) * 100;
                    const played = barPct <= pct;
                    const nearHead = isPlaying && Math.abs(idx - activeBarIdx) <= 2;
                    const pulseBoost = nearHead ? 0.16 * Math.sin(animTick * 0.8 + idx) : 0;
                    const finalH = Math.max(0.14, Math.min(0.98, height + pulseBoost));
                    return (
                      <div
                        key={idx}
                        style={{ height: `${Math.round(finalH * 100)}%` }}
                        className={`flex-1 rounded-full transition-colors duration-75 ${
                          played ? 'bg-[#C25E28]' : 'bg-[#C7BFAE] group-hover:bg-[#B2A995]'
                        }`}
                      />
                    );
                  })}

                  {duration > 0 && (
                    <div
                      style={{ left: `${pct}%` }}
                      className="pointer-events-none absolute top-0.5 bottom-0.5 w-0.5 bg-[#1E1C18]"
                    />
                  )}

                  {scrubPct !== null && duration > 0 && (
                    <div
                      style={{ left: `${scrubPct}%` }}
                      className="pointer-events-none absolute -top-7 -translate-x-1/2 rounded-md bg-[#1E1C18] px-1.5 py-0.5 font-mono text-[10px] text-[#F7F4EE] shadow"
                    >
                      {formatTime((scrubPct / 100) * duration)}
                    </div>
                  )}
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>
    </div>
  );
}
