import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  Check,
  CheckCircle2,
  ChevronDown,
  Copy,
  Download,
  FileText,
  FlaskConical,
  GitCompare,
  HelpCircle,
  History,
  ListChecks,
  Lock,
  MessageCircleQuestion,
  Play,
  Plus,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import AudioPlayerBar from './components/AudioPlayerBar';
import CustomCursor from './components/CustomCursor';
import SpotlightCard from './components/SpotlightCard';
import TaskPreviewModal from './components/TaskPreviewModal';
import TopGatewayDrawer from './components/TopGatewayDrawer';
import TranscriptDrawer from './components/TranscriptDrawer';
import { formatTime, getInitials } from './utils/format';

export default function App() {
  const [meetings, setMeetings] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [activeTab, setActiveTab] = useState('decisions');
  const [highlightedKey, setHighlightedKey] = useState('');
  const [ownerFilter, setOwnerFilter] = useState('ALL');
  const [hoveredCardId, setHoveredCardId] = useState(null);
  const [isScrolled, setIsScrolled] = useState(false);

  // V2 Features: Ask Meeting Q&A, Live Proof Gate Tester, Owner Digest Copy
  const [askInput, setAskInput] = useState('');
  const [asking, setAsking] = useState(false);
  const [testClaimInput, setTestClaimInput] = useState('');
  const [testClaimResult, setTestClaimResult] = useState(null);
  const [testingClaim, setTestingClaim] = useState(false);
  const [digestCopied, setDigestCopied] = useState(false);

  const [gatewayOpen, setGatewayOpen] = useState(false);
  const [transcriptOpen, setTranscriptOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 1024 : true
  );
  const [taskPreviewItem, setTaskPreviewItem] = useState(null);
  const [comparing, setComparing] = useState(false);

  const audioRef = useRef(null);
  const scrollRef = useRef(null);
  const gatewayAnchorRef = useRef(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playbackRate, setPlaybackRate] = useState(1);

  async function loadMeetings(selectMeetingId = null) {
    const res = await fetch('/api/meetings');
    if (!res.ok) return;
    const rows = await res.json();
    setMeetings(rows);
    const target = selectMeetingId || (rows.length > 0 ? rows[0].id : null);
    if (target) {
      setSelectedId(target);
    } else {
      setSelectedId(null);
      setDetail(null);
    }
  }

  async function loadDetail(id) {
    if (!id) return;
    const res = await fetch(`/api/meetings/${id}`);
    if (!res.ok) return;
    const data = await res.json();
    setDetail(data);
  }

  useEffect(() => {
    loadMeetings();
  }, []);

  useEffect(() => {
    if (selectedId) {
      setIsPlaying(false);
      setCurrentTime(0);
      setDuration(0);
      setHighlightedKey('');
      setOwnerFilter('ALL');
      setHoveredCardId(null);
      setIsScrolled(false);
      setTestClaimResult(null);
      if (scrollRef.current) scrollRef.current.scrollTop = 0;
      loadDetail(selectedId);
    }
  }, [selectedId]);

  useEffect(() => {
    if (detail?.meeting?.duration_sec && !duration) {
      setDuration(detail.meeting.duration_sec);
    }
  }, [detail, duration]);

  function handleSeek(sec, utteranceKey = '', openTranscript = false) {
    const audio = audioRef.current;
    const clamped = Math.max(0, sec);
    setCurrentTime(clamped);
    if (audio) {
      audio.currentTime = clamped;
      audio.play().catch(() => {});
    }
    if (utteranceKey) {
      setHighlightedKey(utteranceKey);
    }
    if (openTranscript) {
      setTranscriptOpen(true);
    }
  }

  function handleTogglePlay() {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  }

  function handleChangeRate(rate) {
    setPlaybackRate(rate);
    if (audioRef.current) audioRef.current.playbackRate = rate;
  }

  async function handleSaveSpeaker(speakerId, name) {
    if (!selectedId) return;
    await fetch(`/api/meetings/${selectedId}/speakers`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ speaker_id: speakerId, speaker_name: name }),
    });
    loadDetail(selectedId);
  }

  async function handleReviewItem(itemId, action) {
    await fetch(`/api/items/${itemId}/review`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
    });
    loadDetail(selectedId);
    loadMeetings(selectedId);
  }

  async function handleCompareMeetings(otherId) {
    if (!selectedId || !otherId) return;
    setComparing(true);
    try {
      await fetch(`/api/meetings/${selectedId}/compare/${otherId}`, { method: 'POST' });
      await loadDetail(selectedId);
      setGatewayOpen(false);
      setActiveTab('cross');
    } finally {
      setComparing(false);
    }
  }

  async function handleDeleteMeeting(id) {
    await fetch(`/api/meetings/${id}`, { method: 'DELETE' });
    loadMeetings();
  }

  async function handleAskSubmit(e, preset = null) {
    if (e) e.preventDefault();
    const q = (preset ?? askInput).trim();
    if (!q || !selectedId || asking) return;
    if (!preset) setAskInput('');
    setAsking(true);
    try {
      await fetch(`/api/meetings/${selectedId}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
      });
      await loadDetail(selectedId);
    } finally {
      setAsking(false);
    }
  }

  async function handleVerifyAdHocClaim(e, preset = null) {
    if (e) e.preventDefault();
    const claim = (preset ?? testClaimInput).trim();
    if (!claim || !selectedId || testingClaim) return;
    if (preset) setTestClaimInput(preset);
    setTestingClaim(true);
    try {
      const res = await fetch(`/api/meetings/${selectedId}/verify-claim`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ claim }),
      });
      if (res.ok) setTestClaimResult(await res.json());
    } finally {
      setTestingClaim(false);
    }
  }

  function copyOwnerDigest(owner, items) {
    const lines = items.map(
      (a, idx) =>
        `${idx + 1}. ${a.summary}${a.resolved_date ? ` (Due: ${a.resolved_date})` : ''} — [${formatTime(a.start_sec)}] "${a.exact_quote}"`
    );
    const text = `Hi ${owner}, your verified action items from *${detail?.meeting?.title}*:\n\n${lines.join('\n')}`;
    navigator.clipboard?.writeText(text);
    setDigestCopied(true);
    setTimeout(() => setDigestCopied(false), 1800);
  }

  const utterances = detail?.utterances || [];
  const activeUtterance = useMemo(() => {
    return utterances.find((u) => currentTime >= u.start_sec && currentTime <= u.end_sec) || null;
  }, [utterances, currentTime]);

  const actionOwners = useMemo(() => {
    if (!detail?.action_items) return [];
    const set = new Set();
    detail.action_items.forEach((a) => {
      if (a.owner) set.add(a.owner);
    });
    return Array.from(set);
  }, [detail]);

  const visibleActions = useMemo(() => {
    const list = detail?.action_items || [];
    if (ownerFilter === 'ALL') return list;
    return list.filter((a) => a.owner === ownerFilter);
  }, [detail, ownerFilter]);

  const tabs = detail
    ? [
        { id: 'decisions', label: 'Decisions', count: detail.decisions.length, icon: CheckCircle2 },
        { id: 'actions', label: 'Actions', count: detail.action_items.length, icon: ListChecks },
        { id: 'questions', label: 'Questions', count: detail.open_questions.length, icon: HelpCircle },
        { id: 'ask', label: 'Ask Meeting', count: (detail.qa_history || []).length, icon: MessageCircleQuestion },
        { id: 'cross', label: 'Cross-Meeting', count: detail.cross_meeting_flags.length, icon: GitCompare },
        { id: 'blocked', label: 'Proof Gate', count: detail.blocked_items.length, icon: ShieldAlert },
      ]
    : [];

  return (
    <div className="h-screen flex overflow-hidden bg-[#EFECE6] text-[#1E1C18]">
      <CustomCursor />

      <div className="relative flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        <div
          ref={scrollRef}
          onScroll={(e) => {
            const top = e.currentTarget.scrollTop;
            setIsScrolled((prev) => (prev ? top > 12 : top > 48));
          }}
          className="flex-1 flex flex-col min-w-0 overflow-y-auto"
        >
          <header className="sticky top-0 z-30 border-b border-[#D8D1C3] bg-[#EFECE6]/90 backdrop-blur-xl px-6 py-3.5">
            <div className="mx-auto max-w-6xl flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#C25E28]/15 border border-[#C25E28]/35 text-[#9E4414]">
                  <ShieldCheck className="h-4 w-4" />
                </div>

                <div ref={gatewayAnchorRef} className="relative min-w-0">
                  <motion.button
                    whileHover={{ scale: 1.01 }}
                    whileTap={{ scale: 0.98 }}
                    onClick={() => setGatewayOpen((v) => !v)}
                    className="flex items-center gap-2 rounded-full border border-[#D8D1C3] bg-[#F7F4EE] hover:bg-[#E6E1D6] px-3.5 py-1.5 text-left transition cursor-pointer min-w-0"
                  >
                    <span className="text-xs font-semibold text-[#1E1C18] truncate max-w-52 sm:max-w-72">
                      {detail ? detail.meeting.title : 'Select or Upload Meeting'}
                    </span>
                    {detail && (
                      <span className="hidden sm:inline font-mono text-[11px] text-[#5C574E] shrink-0">
                        {detail.meeting.meeting_date}
                      </span>
                    )}
                    <motion.span
                      animate={{ rotate: gatewayOpen ? 180 : 0 }}
                      transition={{ duration: 0.2 }}
                      className="text-[#5C574E] shrink-0"
                    >
                      <ChevronDown className="h-3.5 w-3.5" />
                    </motion.span>
                  </motion.button>

                  <TopGatewayDrawer
                    isOpen={gatewayOpen}
                    onClose={() => setGatewayOpen(false)}
                    anchorRef={gatewayAnchorRef}
                    meetings={meetings}
                    selectedId={selectedId}
                    onSelectMeeting={(id) => setSelectedId(id)}
                    onDeleteMeeting={handleDeleteMeeting}
                    onCompare={handleCompareMeetings}
                    comparing={comparing}
                    onUploaded={(newId) => loadMeetings(newId)}
                  />
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {detail && (
                  <>
                    <a
                      href={`/api/meetings/${selectedId}/export`}
                      title="Export verified Markdown minutes"
                      className="hidden md:flex items-center gap-1.5 rounded-full border border-[#D8D1C3] bg-[#F7F4EE] px-3 py-1.5 text-xs font-medium text-[#1E1C18] hover:bg-[#E6E1D6] transition"
                    >
                      <Download className="h-3.5 w-3.5 text-[#C25E28]" />
                      <span>Export MOM</span>
                    </a>

                    <motion.button
                      whileTap={{ scale: 0.96 }}
                      onClick={() => setActiveTab('blocked')}
                      className="hidden sm:flex items-center gap-1.5 rounded-full border border-[#B9DEC7] bg-[#E3F0E8] px-3 py-1.5 text-[11px] font-medium text-[#1F6E43] hover:brightness-95 transition cursor-pointer"
                    >
                      <Lock className="h-3 w-3" />
                      <span>{detail.decisions.length + detail.action_items.length + detail.open_questions.length} verified</span>
                    </motion.button>

                    <motion.button
                      whileTap={{ scale: 0.96 }}
                      onClick={() => setTranscriptOpen((v) => !v)}
                      className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
                        transcriptOpen
                          ? 'border-[#C25E28]/45 bg-[#C25E28]/12 text-[#9E4414]'
                          : 'border-[#D8D1C3] bg-[#F7F4EE] text-[#1E1C18] hover:bg-[#E6E1D6]'
                      }`}
                    >
                      <FileText className="h-3.5 w-3.5" />
                      <span>Transcript</span>
                    </motion.button>
                  </>
                )}
              </div>
            </div>
          </header>

          {!detail ? (
            <main className="flex-1 flex items-center justify-center p-6">
              <SpotlightCard className="max-w-md p-10 text-center">
                <ShieldCheck className="h-10 w-10 text-[#C25E28] mx-auto mb-4" />
                <h1 className="text-xl font-semibold text-[#1E1C18] tracking-tight">Proof-or-Silence V2</h1>
                <p className="text-sm text-[#5C574E] mt-2 leading-relaxed">
                  Upload a 30+ minute Hinglish audio file. Every decision, consolidated action
                  item, and Q&amp;A answer is verified against playable audio proof.
                </p>
                <motion.button
                  whileHover={{ scale: 1.03 }}
                  whileTap={{ scale: 0.97 }}
                  onClick={() => setGatewayOpen(true)}
                  className="mt-6 inline-flex items-center gap-2 rounded-full bg-[#C25E28] px-6 py-2.5 text-xs font-semibold text-[#F7F4EE] shadow-sm hover:bg-[#A84D1D] cursor-pointer"
                >
                  <Plus className="h-4 w-4" /> Open Meeting Gateway
                </motion.button>
              </SpotlightCard>
            </main>
          ) : (
            <main className="mx-auto w-full max-w-5xl flex-1 px-6 pt-7 pb-32 space-y-6">
              <div className="flex flex-col gap-4">
                <div>
                  <div className="flex items-center gap-2 text-[11px] font-mono text-[#5C574E] mb-1">
                    <span className="rounded bg-[#C25E28]/12 px-1.5 py-0.5 text-[#9E4414] font-semibold">V2</span>
                    <span>ANCHORED TO {detail.meeting.meeting_date}</span>
                    <span>•</span>
                    <span>{formatTime(duration || detail.meeting.duration_sec)}</span>
                    {detail.superseded_decisions.length > 0 && (
                      <>
                        <span>•</span>
                        <span className="text-[#9A5B13] font-medium">{detail.superseded_decisions.length} reversal collapsed</span>
                      </>
                    )}
                  </div>
                  <h2 className="text-2xl font-semibold tracking-tight text-[#1E1C18]">{detail.meeting.title}</h2>
                </div>

                <div className="inline-flex w-fit max-w-full flex-nowrap overflow-x-auto items-center gap-1 rounded-xl border border-[#D8D1C3] bg-[#E6E1D6] p-1">
                  {tabs.map((t) => {
                    const Icon = t.icon;
                    const active = activeTab === t.id;
                    return (
                      <button
                        key={t.id}
                        onClick={() => setActiveTab(t.id)}
                        className={`relative shrink-0 whitespace-nowrap flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                          active ? 'text-[#1E1C18]' : 'text-[#5C574E] hover:text-[#1E1C18]'
                        }`}
                      >
                        {active && (
                          <motion.div
                            layoutId="activeTabPill"
                            transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                            className="absolute inset-0 rounded-lg bg-[#F7F4EE] border border-[#D8D1C3] shadow-2xs"
                          />
                        )}
                        <Icon className={`relative z-10 h-3.5 w-3.5 ${active ? 'text-[#C25E28]' : ''}`} />
                        <span className="relative z-10">{t.label}</span>
                        <span className="relative z-10 font-mono text-[10px] text-[#5C574E]">{t.count}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <AnimatePresence mode="wait">
                {activeTab === 'decisions' && (
                  <motion.div
                    key="tab-decisions"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.18 }}
                    className="space-y-3"
                  >
                    {detail.decisions.length === 0 ? (
                      <EmptyState text="No verified decisions passed the Proof Gate in this call." />
                    ) : (
                      detail.decisions.map((d, idx) => {
                        const hasReversals = d.superseded_decisions && d.superseded_decisions.length > 0;
                        const isExpanded = hoveredCardId === d.id;
                        const mentionCount = (d.mentions || []).length;
                        return (
                          <div
                            key={d.id}
                            onMouseEnter={() => setHoveredCardId(d.id)}
                            onMouseLeave={() => setHoveredCardId(null)}
                          >
                            <SpotlightCard
                              delay={idx * 0.03}
                              accent={hasReversals ? 'rgba(154, 91, 19, 0.10)' : 'rgba(194, 94, 40, 0.10)'}
                              className={`p-4 transition-shadow duration-200 ${
                                isExpanded ? 'shadow-lg shadow-[#1E1C18]/8 border-[#BEB5A3]' : ''
                              }`}
                            >
                              <div className="flex items-start justify-between gap-3">
                                <div className="space-y-1.5 min-w-0 flex-1">
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E3F0E8] border border-[#B9DEC7] px-2 py-0.5 text-[10px] font-semibold text-[#1F6E43]">
                                      <span className="h-1.5 w-1.5 rounded-full bg-[#1F6E43]" />
                                      {hasReversals ? 'Final Decision' : 'Verified'}
                                    </span>
                                    {d.resolved_date && (
                                      <span className="inline-flex items-center gap-1 rounded-full border border-[#D8D1C3] bg-[#EFECE6] px-2 py-0.5 font-mono text-[10px] text-[#1E1C18]">
                                        <Calendar className="h-2.5 w-2.5 text-[#C25E28]" /> {d.resolved_date}
                                      </span>
                                    )}
                                    {hasReversals && (
                                      <span className="inline-flex items-center gap-1 rounded-full border border-[#E5CCA3] bg-[#F6EBD8] px-2 py-0.5 text-[10px] font-medium text-[#9A5B13]">
                                        <History className="h-2.5 w-2.5" /> Reversal
                                      </span>
                                    )}
                                    {mentionCount > 1 && (
                                      <span className="inline-flex items-center rounded-full border border-[#D8D1C3] bg-[#EFECE6] px-2 py-0.5 font-mono text-[10px] text-[#5C574E]">
                                        Consolidated {mentionCount}×
                                      </span>
                                    )}
                                  </div>
                                  <h3 className="text-sm font-semibold text-[#1E1C18] leading-snug">{d.summary}</h3>
                                </div>

                                <motion.button
                                  whileHover={{ scale: 1.05 }}
                                  whileTap={{ scale: 0.94 }}
                                  onClick={() => handleSeek(d.start_sec, d.utterance_key)}
                                  className="flex shrink-0 items-center gap-1 rounded-full border border-[#C25E28]/35 bg-[#C25E28]/12 px-3 py-1.5 font-mono text-[11px] font-medium text-[#9E4414] hover:bg-[#C25E28]/20 cursor-pointer"
                                >
                                  <Play className="h-3 w-3 fill-current" /> {formatTime(d.start_sec)}
                                </motion.button>
                              </div>

                              <AnimatePresence>
                                {isExpanded && (
                                  <motion.div
                                    initial={{ height: 0, opacity: 0 }}
                                    animate={{ height: 'auto', opacity: 1 }}
                                    exit={{ height: 0, opacity: 0 }}
                                    transition={{ duration: 0.2, ease: 'easeOut' }}
                                    className="overflow-hidden"
                                  >
                                    <div className="mt-3 pt-3 border-t border-[#D8D1C3] space-y-2.5">
                                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
                                        <span className="text-[#1F6E43] font-semibold">
                                          {d.match_score}% Verified Quote • {d.confidence_score}% Confidence
                                        </span>
                                        {mentionCount > 1 && (
                                          <div className="flex flex-wrap items-center gap-1">
                                            {d.mentions.map((m) => (
                                              <button
                                                key={m.utterance_key}
                                                onClick={() => handleSeek(m.start_sec, m.utterance_key, true)}
                                                className="rounded-full border border-[#D8D1C3] bg-[#EFECE6] px-2 py-0.5 text-[10px] text-[#1E1C18] hover:border-[#C25E28] cursor-pointer"
                                              >
                                                ▶ {formatTime(m.start_sec)}
                                              </button>
                                            ))}
                                          </div>
                                        )}
                                      </div>

                                      <button
                                        onClick={() => handleSeek(d.start_sec, d.utterance_key, true)}
                                        className="w-full text-left rounded-xl bg-[#EFECE6] border border-[#D8D1C3] px-3 py-2 text-xs text-[#1E1C18] italic hover:border-[#C25E28]/50 transition cursor-pointer"
                                      >
                                        &ldquo;{d.exact_quote}&rdquo;
                                      </button>

                                      {hasReversals &&
                                        d.superseded_decisions.map((sup) => (
                                          <div
                                            key={sup.id}
                                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F6EBD8]/70 border border-[#E5CCA3] px-3 py-2 text-xs"
                                          >
                                            <div className="flex items-center gap-1.5 min-w-0 flex-1">
                                              <span className="font-mono text-[10px] text-[#A33030]">{formatTime(sup.start_sec)}</span>
                                              <span className="line-through text-[#5C574E] truncate">{sup.summary}</span>
                                              <ArrowRight className="h-3 w-3 text-[#9A5B13] shrink-0" />
                                            </div>
                                            <button
                                              onClick={() => handleSeek(sup.start_sec, sup.utterance_key, true)}
                                              className="rounded-full bg-[#F7F4EE] border border-[#E5CCA3] px-2 py-0.5 font-mono text-[10px] font-medium text-[#9A5B13] cursor-pointer"
                                            >
                                              ▶ Hear Old
                                            </button>
                                          </div>
                                        ))}
                                    </div>
                                  </motion.div>
                                )}
                              </AnimatePresence>
                            </SpotlightCard>
                          </div>
                        );
                      })
                    )}
                  </motion.div>
                )}

                {activeTab === 'actions' && (
                  <motion.div
                    key="tab-actions"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.18 }}
                    className="space-y-4"
                  >
                    {actionOwners.length > 0 && (
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <button
                            onClick={() => setOwnerFilter('ALL')}
                            className={`rounded-full px-3 py-1 text-xs border transition cursor-pointer ${
                              ownerFilter === 'ALL'
                                ? 'bg-[#C25E28] border-[#C25E28] text-[#F7F4EE]'
                                : 'bg-[#F7F4EE] border-[#D8D1C3] text-[#5C574E] hover:text-[#1E1C18]'
                            }`}
                          >
                            All ({detail.action_items.length})
                          </button>
                          {actionOwners.map((owner) => (
                            <button
                              key={owner}
                              onClick={() => setOwnerFilter(owner)}
                              className={`rounded-full px-3 py-1 text-xs border transition cursor-pointer ${
                                ownerFilter === owner
                                  ? 'bg-[#C25E28] border-[#C25E28] text-[#F7F4EE]'
                                  : 'bg-[#F7F4EE] border-[#D8D1C3] text-[#5C574E] hover:text-[#1E1C18]'
                              }`}
                            >
                              {owner}
                            </button>
                          ))}
                        </div>

                        {ownerFilter !== 'ALL' && visibleActions.length > 0 && (
                          <button
                            onClick={() => copyOwnerDigest(ownerFilter, visibleActions)}
                            className="inline-flex items-center gap-1.5 rounded-full border border-[#D8D1C3] bg-[#F7F4EE] px-3 py-1 text-xs font-medium text-[#1E1C18] hover:bg-[#E6E1D6] cursor-pointer"
                          >
                            {digestCopied ? <Check className="h-3.5 w-3.5 text-[#1F6E43]" /> : <Copy className="h-3.5 w-3.5 text-[#C25E28]" />}
                            {digestCopied ? `Copied ${ownerFilter}'s Digest!` : `Copy ${ownerFilter}'s Task Digest`}
                          </button>
                        )}
                      </div>
                    )}

                    {visibleActions.length === 0 ? (
                      <EmptyState text="No verified action items match this filter." />
                    ) : (
                      <div className="space-y-3">
                        {visibleActions.map((a, idx) => {
                          const isExpanded = hoveredCardId === a.id;
                          const mentionCount = (a.mentions || []).length;
                          return (
                            <div
                              key={a.id}
                              onMouseEnter={() => setHoveredCardId(a.id)}
                              onMouseLeave={() => setHoveredCardId(null)}
                            >
                              <SpotlightCard
                                delay={idx * 0.03}
                                accent="rgba(43, 80, 142, 0.09)"
                                className={`p-4 transition-shadow duration-200 ${
                                  isExpanded ? 'shadow-lg shadow-[#1E1C18]/8 border-[#BEB5A3]' : ''
                                }`}
                              >
                                <div className="flex items-start justify-between gap-3">
                                  <div className="flex items-start gap-2.5 min-w-0 flex-1">
                                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#C6D5EB] bg-[#E5ECF6] font-mono text-[10px] font-semibold text-[#2B508E] mt-0.5">
                                      {getInitials(a.owner)}
                                    </div>
                                    <div className="space-y-1 min-w-0">
                                      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                                        <span className="font-semibold text-[#2B508E]">{a.owner || 'Unassigned'}</span>
                                        {(a.resolved_date || a.raw_deadline) && (
                                          <span className="inline-flex items-center gap-1 rounded-full border border-[#B9DEC7] bg-[#E3F0E8] px-2 py-0.5 font-mono text-[10px] text-[#1F6E43]">
                                            <Calendar className="h-2.5 w-2.5" />
                                            {a.resolved_date || a.raw_deadline}
                                          </span>
                                        )}
                                        {mentionCount > 1 && (
                                          <span className="rounded-full border border-[#D8D1C3] bg-[#EFECE6] px-2 py-0.5 font-mono text-[10px] text-[#5C574E]">
                                            Mentioned {mentionCount}×
                                          </span>
                                        )}
                                      </div>
                                      <h3 className="text-sm font-semibold text-[#1E1C18] leading-snug">{a.summary}</h3>
                                    </div>
                                  </div>

                                  <motion.button
                                    whileHover={{ scale: 1.05 }}
                                    whileTap={{ scale: 0.94 }}
                                    onClick={() => handleSeek(a.start_sec, a.utterance_key)}
                                    className="flex shrink-0 items-center gap-1 rounded-full border border-[#C25E28]/35 bg-[#C25E28]/12 px-2.5 py-1.5 font-mono text-[11px] text-[#9E4414] hover:bg-[#C25E28]/20 cursor-pointer"
                                  >
                                    <Play className="h-3 w-3 fill-current" /> {formatTime(a.start_sec)}
                                  </motion.button>
                                </div>

                                <AnimatePresence>
                                  {isExpanded && (
                                    <motion.div
                                      initial={{ height: 0, opacity: 0 }}
                                      animate={{ height: 'auto', opacity: 1 }}
                                      exit={{ height: 0, opacity: 0 }}
                                      transition={{ duration: 0.2, ease: 'easeOut' }}
                                      className="overflow-hidden"
                                    >
                                      <div className="mt-3 pt-3 border-t border-[#D8D1C3] space-y-2">
                                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
                                          <span className="text-[#1F6E43] font-semibold">
                                            {a.match_score}% Verified • {a.confidence_score}% Conf
                                          </span>
                                          <div className="flex flex-wrap items-center gap-1.5">
                                            {mentionCount > 1 &&
                                              a.mentions.map((m) => (
                                                <button
                                                  key={m.utterance_key}
                                                  onClick={() => handleSeek(m.start_sec, m.utterance_key, true)}
                                                  className="rounded-full border border-[#D8D1C3] bg-[#EFECE6] px-2 py-0.5 text-[10px] text-[#1E1C18] hover:border-[#C25E28] cursor-pointer"
                                                >
                                                  ▶ {formatTime(m.start_sec)}
                                                </button>
                                              ))}
                                            <button
                                              onClick={() => setTaskPreviewItem(a)}
                                              className="inline-flex items-center gap-1 rounded-full border border-[#D8D1C3] bg-[#EFECE6] px-2.5 py-0.5 font-sans text-[11px] font-medium text-[#1E1C18] hover:bg-[#E6E1D6] cursor-pointer"
                                            >
                                              <Send className="h-3 w-3 text-[#C25E28]" /> Send Task
                                            </button>
                                          </div>
                                        </div>

                                        <button
                                          onClick={() => handleSeek(a.start_sec, a.utterance_key, true)}
                                          className="w-full text-left rounded-xl bg-[#EFECE6] border border-[#D8D1C3] px-3 py-2 text-xs text-[#1E1C18] italic hover:border-[#C25E28]/50 transition cursor-pointer"
                                        >
                                          &ldquo;{a.exact_quote}&rdquo;
                                        </button>
                                      </div>
                                    </motion.div>
                                  )}
                                </AnimatePresence>
                              </SpotlightCard>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </motion.div>
                )}

                {activeTab === 'questions' && (
                  <motion.div
                    key="tab-questions"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.18 }}
                    className="space-y-3"
                  >
                    {detail.open_questions.length === 0 ? (
                      <EmptyState text="No unresolved open questions found in this meeting." />
                    ) : (
                      detail.open_questions.map((q, idx) => {
                        const isExpanded = hoveredCardId === q.id;
                        return (
                          <div
                            key={q.id}
                            onMouseEnter={() => setHoveredCardId(q.id)}
                            onMouseLeave={() => setHoveredCardId(null)}
                          >
                            <SpotlightCard
                              delay={idx * 0.03}
                              accent="rgba(97, 61, 138, 0.09)"
                              className={`p-4 transition-shadow duration-200 ${
                                isExpanded ? 'shadow-lg shadow-[#1E1C18]/8 border-[#BEB5A3]' : ''
                              }`}
                            >
                              <div className="flex items-start justify-between gap-3">
                                <div className="space-y-1.5 min-w-0 flex-1">
                                  <span className="inline-block text-[10px] font-semibold text-[#613D8A] bg-[#EFE8F6] border border-[#D8C7EB] rounded-full px-2 py-0.5">
                                    Open Question {q.owner ? `• ${q.owner}` : ''}
                                  </span>
                                  <h3 className="text-sm font-semibold text-[#1E1C18] leading-snug">{q.summary}</h3>
                                </div>
                                <motion.button
                                  whileHover={{ scale: 1.05 }}
                                  whileTap={{ scale: 0.94 }}
                                  onClick={() => handleSeek(q.start_sec, q.utterance_key)}
                                  className="flex shrink-0 items-center gap-1 rounded-full border border-[#C25E28]/35 bg-[#C25E28]/12 px-3 py-1.5 font-mono text-[11px] text-[#9E4414] hover:bg-[#C25E28]/20 cursor-pointer"
                                >
                                  <Play className="h-3 w-3 fill-current" /> {formatTime(q.start_sec)}
                                </motion.button>
                              </div>

                              <AnimatePresence>
                                {isExpanded && (
                                  <motion.div
                                    initial={{ height: 0, opacity: 0 }}
                                    animate={{ height: 'auto', opacity: 1 }}
                                    exit={{ height: 0, opacity: 0 }}
                                    transition={{ duration: 0.2, ease: 'easeOut' }}
                                    className="overflow-hidden"
                                  >
                                    <div className="mt-3 pt-3 border-t border-[#D8D1C3] space-y-2">
                                      <div className="text-[11px] font-mono text-[#1F6E43] font-semibold">
                                        {q.match_score}% Verified Quote • {q.confidence_score}% Confidence
                                      </div>
                                      <button
                                        onClick={() => handleSeek(q.start_sec, q.utterance_key, true)}
                                        className="w-full text-left rounded-xl bg-[#EFECE6] border border-[#D8D1C3] px-3 py-2 text-xs text-[#1E1C18] italic hover:border-[#C25E28]/50 transition cursor-pointer"
                                      >
                                        &ldquo;{q.exact_quote}&rdquo;
                                      </button>
                                    </div>
                                  </motion.div>
                                )}
                              </AnimatePresence>
                            </SpotlightCard>
                          </div>
                        );
                      })
                    )}
                  </motion.div>
                )}

                {/* V2 NEW TAB: ASK THE MEETING (PROOF-OR-SILENCE Q&A) */}
                {activeTab === 'ask' && (
                  <motion.div
                    key="tab-ask"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.18 }}
                    className="space-y-4"
                  >
                    <SpotlightCard className="p-4 space-y-3">
                      <form onSubmit={handleAskSubmit} className="flex gap-2">
                        <input
                          type="text"
                          value={askInput}
                          onChange={(e) => setAskInput(e.target.value)}
                          placeholder="Ask anything about this call in English or Hinglish..."
                          className="flex-1 rounded-xl border border-[#D8D1C3] bg-[#EFECE6] px-3.5 py-2 text-xs text-[#1E1C18] placeholder:text-[#8A8377] focus:border-[#C25E28] focus:outline-none"
                        />
                        <button
                          type="submit"
                          disabled={asking || !askInput.trim()}
                          className="flex items-center gap-1.5 rounded-xl bg-[#C25E28] px-4 py-2 text-xs font-semibold text-[#F7F4EE] hover:bg-[#A84D1D] disabled:opacity-50 cursor-pointer"
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          {asking ? 'Verifying...' : 'Ask'}
                        </button>
                      </form>

                      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <span className="text-[#5C574E]">Try asking:</span>
                        {[
                          'Why was Wednesday launch cancelled?',
                          'Who owns the Q4 launch?',
                          'What is our AWS server budget?',
                        ].map((preset) => (
                          <button
                            key={preset}
                            onClick={() => handleAskSubmit(null, preset)}
                            className="rounded-full border border-[#D8D1C3] bg-[#EFECE6] px-2.5 py-0.5 text-[#1E1C18] hover:border-[#C25E28] cursor-pointer"
                          >
                            {preset}
                          </button>
                        ))}
                      </div>
                    </SpotlightCard>

                    {(detail.qa_history || []).length === 0 ? (
                      <EmptyState text="Ask a question above. If it was discussed, you get a cited answer with clickable timestamps; if not, Proof-or-Silence refuses to guess." />
                    ) : (
                      detail.qa_history.map((qa) => (
                        <SpotlightCard
                          key={qa.id}
                          className={`p-4 space-y-2.5 ${qa.grounded ? 'border-[#B9DEC7]' : 'border-[#E5CCA3]'}`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="text-xs font-semibold text-[#1E1C18]">Q: {qa.question}</div>
                            <span
                              className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                                qa.grounded
                                  ? 'bg-[#E3F0E8] text-[#1F6E43] border border-[#B9DEC7]'
                                  : 'bg-[#F6EBD8] text-[#9A5B13] border border-[#E5CCA3]'
                              }`}
                            >
                              {qa.grounded ? 'Verified Answer' : 'Silence (Not Discussed)'}
                            </span>
                          </div>
                          <p className="text-sm text-[#1E1C18] leading-relaxed">{qa.answer}</p>
                          {(qa.citations || []).length > 0 && (
                            <div className="space-y-1.5 pt-1">
                              {qa.citations.map((c, idx) => (
                                <button
                                  key={`${c.utterance_key}-${idx}`}
                                  onClick={() => handleSeek(c.start_sec, c.utterance_key, true)}
                                  className="w-full flex items-center justify-between gap-2 rounded-xl border border-[#D8D1C3] bg-[#EFECE6] px-3 py-2 text-left text-xs hover:border-[#C25E28]/50 cursor-pointer"
                                >
                                  <span className="italic text-[#1E1C18] truncate">
                                    <strong>{c.speaker_name}:</strong> &ldquo;{c.exact_quote}&rdquo;
                                  </span>
                                  <span className="shrink-0 font-mono text-[11px] font-medium text-[#9E4414]">
                                    ▶ {formatTime(c.start_sec)} ({c.match_score}%)
                                  </span>
                                </button>
                              ))}
                            </div>
                          )}
                        </SpotlightCard>
                      ))
                    )}
                  </motion.div>
                )}

                {activeTab === 'cross' && (
                  <motion.div
                    key="tab-cross"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.18 }}
                    className="space-y-3"
                  >
                    {detail.cross_meeting_flags.length === 0 ? (
                      <EmptyState text="No cross-meeting contradictions flagged yet. Open Meeting Gateway at the top and click Compare on an earlier meeting." />
                    ) : (
                      detail.cross_meeting_flags.map((f, idx) => (
                        <SpotlightCard key={f.id} delay={idx * 0.03} accent="rgba(163, 48, 48, 0.08)" className="p-5 space-y-3 border-[#E7BABA]">
                          <div className="flex items-center gap-2 text-xs font-semibold text-[#A33030]">
                            <AlertTriangle className="h-4 w-4" />
                            Contradiction: {f.topic}
                          </div>
                          <p className="text-sm text-[#1E1C18]">{f.summary}</p>
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                            <div className="rounded-xl border border-[#D8D1C3] bg-[#EFECE6] p-3 space-y-1">
                              <div className="font-mono text-[10px] text-[#5C574E]">
                                MEETING 1 • {formatTime(f.meeting1_evidence.start_sec)}
                              </div>
                              <div className="text-[#1E1C18] font-medium">{f.meeting1_evidence.summary}</div>
                              <div className="italic text-[#5C574E]">&ldquo;{f.meeting1_evidence.exact_quote}&rdquo;</div>
                            </div>
                            <div className="rounded-xl border border-[#C25E28]/35 bg-[#EFECE6] p-3 space-y-1">
                              <div className="flex items-center justify-between">
                                <span className="font-mono text-[10px] text-[#9E4414] font-semibold">
                                  CURRENT • {formatTime(f.meeting2_evidence.start_sec)}
                                </span>
                                <button
                                  onClick={() => handleSeek(f.meeting2_evidence.start_sec, f.meeting2_evidence.utterance_key, true)}
                                  className="font-mono text-[11px] text-[#9E4414] hover:underline cursor-pointer font-semibold"
                                >
                                  ▶ Play
                                </button>
                              </div>
                              <div className="text-[#1E1C18] font-medium">{f.meeting2_evidence.summary}</div>
                              <div className="italic text-[#5C574E]">&ldquo;{f.meeting2_evidence.exact_quote}&rdquo;</div>
                            </div>
                          </div>
                        </SpotlightCard>
                      ))
                    )}
                  </motion.div>
                )}

                {activeTab === 'blocked' && (
                  <motion.div
                    key="tab-blocked"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.18 }}
                    className="space-y-4"
                  >
                    {/* V2 Live Proof Gate Stress-Tester */}
                    <SpotlightCard className="p-4 space-y-3">
                      <div className="flex items-center gap-2 text-xs font-semibold text-[#1E1C18]">
                        <FlaskConical className="h-4 w-4 text-[#C25E28]" />
                        Live Proof Gate Stress-Tester (Test Real vs. Fake Claims)
                      </div>
                      <form onSubmit={handleVerifyAdHocClaim} className="flex gap-2">
                        <input
                          type="text"
                          value={testClaimInput}
                          onChange={(e) => setTestClaimInput(e.target.value)}
                          placeholder="Paste a real quote or type a fake hallucination to test rapidfuzz >= 82%..."
                          className="flex-1 rounded-xl border border-[#D8D1C3] bg-[#EFECE6] px-3 py-1.5 text-xs text-[#1E1C18] placeholder:text-[#8A8377] focus:border-[#C25E28] focus:outline-none"
                        />
                        <button
                          type="submit"
                          disabled={testingClaim || !testClaimInput.trim()}
                          className="rounded-xl bg-[#C25E28] px-4 py-1.5 text-xs font-semibold text-[#F7F4EE] hover:bg-[#A84D1D] disabled:opacity-50 cursor-pointer"
                        >
                          {testingClaim ? 'Testing...' : 'Verify Claim'}
                        </button>
                      </form>
                      <div className="flex flex-wrap gap-1.5 text-[11px]">
                        <button
                          onClick={() => handleVerifyAdHocClaim(null, 'Approve 50 lakh marketing budget immediately')}
                          className="rounded-full border border-[#E7BABA] bg-[#F7E4E4] px-2.5 py-0.5 text-[#A33030] cursor-pointer"
                        >
                          Test Fake Claim (50L budget)
                        </button>
                        <button
                          onClick={() => handleVerifyAdHocClaim(null, 'Wednesday launch bilkul nahi kar sakte')}
                          className="rounded-full border border-[#B9DEC7] bg-[#E3F0E8] px-2.5 py-0.5 text-[#1F6E43] cursor-pointer"
                        >
                          Test Real Hinglish Quote
                        </button>
                      </div>

                      {testClaimResult && (
                        <div
                          className={`rounded-xl border p-3 text-xs space-y-1.5 ${
                            testClaimResult.passed
                              ? 'border-[#B9DEC7] bg-[#E3F0E8]/70 text-[#1F6E43]'
                              : 'border-[#E7BABA] bg-[#F7E4E4]/70 text-[#A33030]'
                          }`}
                        >
                          <div className="font-mono font-semibold">{testClaimResult.reason}</div>
                          {testClaimResult.matched_utterance && (
                            <button
                              onClick={() =>
                                handleSeek(
                                  testClaimResult.matched_utterance.start_sec,
                                  testClaimResult.matched_utterance.utterance_key,
                                  true
                                )
                              }
                              className="text-left text-[#1E1C18] underline cursor-pointer"
                            >
                              Closest transcript match ({formatTime(testClaimResult.matched_utterance.start_sec)}): &ldquo;
                              {testClaimResult.matched_utterance.text}&rdquo;
                            </button>
                          )}
                        </div>
                      )}
                    </SpotlightCard>

                    <div className="rounded-2xl border border-[#D8D1C3] bg-[#F7F4EE] p-4 text-xs text-[#5C574E] flex items-center gap-3">
                      <Lock className="h-4 w-4 text-[#1F6E43] shrink-0" />
                      <span>
                        Every claim requires <span className="font-mono text-[#1F6E43] font-semibold">&ge; 82% rapidfuzz match</span> and{' '}
                        <span className="font-mono text-[#1F6E43] font-semibold">&ge; 70% confidence</span>. Anything ungrounded is quarantined here.
                      </span>
                    </div>

                    {detail.blocked_items.length === 0 ? (
                      <EmptyState text="0 hallucinations quarantined — every extracted item passed the deterministic Proof Gate." />
                    ) : (
                      detail.blocked_items.map((b, idx) => (
                        <SpotlightCard key={b.id} delay={idx * 0.03} accent="rgba(163, 48, 48, 0.08)" className="p-5 border-[#E7BABA]">
                          <div className="flex items-start justify-between gap-4">
                            <div className="space-y-1">
                              <span className="font-mono text-[10px] uppercase text-[#A33030] font-semibold">
                                Blocked • {b.item_type}
                              </span>
                              <h3 className="text-sm font-medium text-[#1E1C18]">{b.summary}</h3>
                              <p className="text-xs text-[#A33030]">{b.block_reason}</p>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <button
                                onClick={() => handleReviewItem(b.id, 'approve')}
                                className="rounded-full bg-[#E3F0E8] border border-[#B9DEC7] px-3 py-1 text-xs font-medium text-[#1F6E43] hover:brightness-95 cursor-pointer"
                              >
                                Approve
                              </button>
                              <button
                                onClick={() => handleReviewItem(b.id, 'reject')}
                                className="rounded-full bg-[#F7E4E4] border border-[#E7BABA] px-3 py-1 text-xs font-medium text-[#A33030] hover:brightness-95 cursor-pointer"
                              >
                                Reject
                              </button>
                            </div>
                          </div>
                        </SpotlightCard>
                      ))
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </main>
          )}
        </div>

        {detail && (
          <AudioPlayerBar
            audioRef={audioRef}
            audioUrl={`/api/meetings/${selectedId}/audio`}
            isPlaying={isPlaying}
            currentTime={currentTime}
            duration={duration || detail.meeting.duration_sec}
            playbackRate={playbackRate}
            activeUtterance={activeUtterance}
            utterances={utterances}
            isScrolled={isScrolled}
            onPlayStateChange={setIsPlaying}
            onTimeSync={setCurrentTime}
            onDurationChange={(d) => setDuration(d || detail.meeting.duration_sec || 0)}
            onTogglePlay={handleTogglePlay}
            onSeek={(sec, key) => handleSeek(sec, key, false)}
            onChangeRate={handleChangeRate}
          />
        )}
      </div>

      <TranscriptDrawer
        isOpen={transcriptOpen}
        onClose={() => setTranscriptOpen(false)}
        utterances={utterances}
        speakers={detail?.speakers || []}
        activeUtterance={activeUtterance}
        highlightedKey={highlightedKey}
        onSeek={(sec, key) => handleSeek(sec, key, false)}
        onRenameSpeaker={handleSaveSpeaker}
      />

      <TaskPreviewModal
        item={taskPreviewItem}
        meetingTitle={detail?.meeting?.title || 'Meeting'}
        onClose={() => setTaskPreviewItem(null)}
      />
    </div>
  );
}

function EmptyState({ text }) {
  return (
    <div className="rounded-2xl border border-dashed border-[#D8D1C3] bg-[#F7F4EE]/55 p-10 text-center text-xs text-[#5C574E]">
      {text}
    </div>
  );
}
