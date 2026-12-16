import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Check, Search, X } from 'lucide-react';
import { formatTime, speakerBadgeClass, speakerStyle } from '../utils/format';

export default function TranscriptDrawer({
  isOpen,
  onClose,
  utterances,
  speakers,
  activeUtterance,
  highlightedKey,
  onSeek,
  onRenameSpeaker,
}) {
  const [searchQuery, setSearchQuery] = useState('');
  const [autoFollow, setAutoFollow] = useState(true);
  const [drafts, setDrafts] = useState({});
  const [savedId, setSavedId] = useState(null);
  const itemRefs = useRef({});
  const searchRef = useRef(null);

  useEffect(() => {
    const map = {};
    (speakers || []).forEach((s) => {
      map[s.speaker_id] = s.speaker_name;
    });
    setDrafts(map);
  }, [speakers]);

  useEffect(() => {
    if (isOpen && autoFollow && activeUtterance) {
      itemRefs.current[activeUtterance.utterance_key]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }, [isOpen, autoFollow, activeUtterance]);

  useEffect(() => {
    if (isOpen && highlightedKey) {
      setTimeout(() => {
        itemRefs.current[highlightedKey]?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }, 220);
    }
  }, [isOpen, highlightedKey]);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return utterances || [];
    return (utterances || []).filter(
      (u) =>
        u.text.toLowerCase().includes(q) ||
        u.speaker_name.toLowerCase().includes(q) ||
        u.utterance_key.toLowerCase().includes(q)
    );
  }, [utterances, searchQuery]);

  async function saveSpeaker(speakerId) {
    const name = (drafts[speakerId] || '').trim();
    if (!name) return;
    await onRenameSpeaker(speakerId, name);
    setSavedId(speakerId);
    setTimeout(() => setSavedId(null), 1400);
  }

  return (
    <AnimatePresence initial={false}>
      {isOpen && (
        <motion.aside
          initial={{ width: 0, opacity: 0 }}
          animate={{ width: 440, opacity: 1 }}
          exit={{ width: 0, opacity: 0 }}
          transition={{ type: 'spring', stiffness: 340, damping: 32 }}
          className="fixed inset-y-0 right-0 z-40 w-full max-w-md lg:static lg:z-auto lg:max-w-none shrink-0 overflow-hidden border-l border-[#D8D1C3] bg-[#F7F4EE]/98 backdrop-blur-2xl shadow-xl lg:shadow-none flex flex-col"
        >
          <div className="w-full lg:w-[440px] h-full flex flex-col">
          <div className="border-b border-[#D8D1C3] p-4 space-y-3 bg-[#EFECE6]/70">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-[#1E1C18]">Grounded Transcript</h2>
                <p className="text-[11px] text-[#5C574E] font-mono">{utterances.length} diarized turns</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setAutoFollow((v) => !v)}
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition cursor-pointer ${
                    autoFollow
                      ? 'bg-[#C25E28]/12 border-[#C25E28]/35 text-[#9E4414]'
                      : 'bg-[#F7F4EE] border-[#D8D1C3] text-[#5C574E]'
                  }`}
                >
                  Follow {autoFollow ? 'ON' : 'OFF'}
                </button>
                <button
                  onClick={onClose}
                  className="rounded-full border border-[#D8D1C3] p-1.5 text-[#5C574E] hover:text-[#1E1C18] hover:bg-[#E6E1D6] cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="relative">
              <Search className="h-3.5 w-3.5 text-[#8A8377] absolute left-3 top-2.5" />
              <input
                ref={searchRef}
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search Hinglish / Hindi / English..."
                className="w-full rounded-xl border border-[#D8D1C3] bg-[#F7F4EE] pl-8 pr-7 py-1.5 text-xs text-[#1E1C18] placeholder:text-[#8A8377] focus:border-[#C25E28] focus:outline-none"
              />
              {searchQuery && (
                <button
                  onClick={() => setSearchQuery('')}
                  className="absolute right-2.5 top-2 text-[#8A8377] hover:text-[#1E1C18] cursor-pointer"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {(speakers || []).map((s) => {
                const st = speakerStyle(s.speaker_id);
                return (
                  <div
                    key={s.speaker_id}
                    className="flex items-center gap-1.5 rounded-full border border-[#D8D1C3] bg-[#F7F4EE] px-2.5 py-1"
                  >
                    <span className={`h-2 w-2 rounded-full ${st.dot}`} />
                    <input
                      type="text"
                      value={drafts[s.speaker_id] ?? s.speaker_name}
                      onChange={(e) => setDrafts((p) => ({ ...p, [s.speaker_id]: e.target.value }))}
                      onBlur={() => saveSpeaker(s.speaker_id)}
                      onKeyDown={(e) => e.key === 'Enter' && saveSpeaker(s.speaker_id)}
                      className="w-16 bg-transparent text-[11px] font-medium text-[#1E1C18] focus:outline-none"
                    />
                    {savedId === s.speaker_id && <Check className="h-3 w-3 text-[#1F6E43]" />}
                  </div>
                );
              })}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-2 pb-6">
            {filtered.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#D8D1C3] p-8 text-center text-xs text-[#5C574E]">
                No turns matched &ldquo;{searchQuery}&rdquo;.
              </div>
            ) : (
              filtered.map((u) => {
                const isActive = activeUtterance?.utterance_key === u.utterance_key;
                const isHighlighted = highlightedKey === u.utterance_key;
                return (
                  <motion.div
                    key={u.id}
                    ref={(el) => {
                      itemRefs.current[u.utterance_key] = el;
                    }}
                    whileHover={{ x: 2 }}
                    onClick={() => onSeek(u.start_sec, u.utterance_key)}
                    className={`cursor-pointer rounded-xl border p-3 transition ${
                      isHighlighted
                        ? 'border-[#C25E28] bg-[#C25E28]/10'
                        : isActive
                        ? 'border-[#BEB5A3] bg-[#E6E1D6]'
                        : 'border-[#D8D1C3]/75 bg-[#EFECE6]/60 hover:bg-[#EFECE6] hover:border-[#BEB5A3]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className={`rounded-md border px-1.5 py-0.5 text-[10px] font-medium ${speakerBadgeClass(u.speaker_id)}`}>
                        {u.speaker_name}
                      </span>
                      <span className="font-mono text-[10px] text-[#5C574E]">
                        {formatTime(u.start_sec)} • {u.utterance_key}
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed text-[#1E1C18]">{u.text}</p>
                  </motion.div>
                );
              })
            )}
          </div>
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
