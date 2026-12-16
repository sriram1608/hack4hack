import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { upload as uploadToBlob } from '@vercel/blob/client';
import { Check, GitCompare, Loader2, Plus, Trash2, Upload, X } from 'lucide-react';
import { formatTime } from '../utils/format';

export default function TopGatewayDrawer({
  isOpen,
  onClose,
  anchorRef,
  meetings,
  selectedId,
  onSelectMeeting,
  onDeleteMeeting,
  onCompare,
  comparing,
  onUploaded,
}) {
  const [mode, setMode] = useState('list'); // list | upload
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState('Product Sync Meeting');
  const [meetingDate, setMeetingDate] = useState('2026-12-16');
  const [uploading, setUploading] = useState(false);
  const [stage, setStage] = useState('');
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState('');

  const bubbleRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return;
    function onDocMouseDown(e) {
      if (uploading) return;
      if (bubbleRef.current?.contains(e.target) || anchorRef?.current?.contains(e.target)) {
        return;
      }
      onClose();
    }
    document.addEventListener('mousedown', onDocMouseDown);
    return () => document.removeEventListener('mousedown', onDocMouseDown);
  }, [isOpen, uploading, onClose, anchorRef]);

  async function handleFileSubmit(e) {
    e.preventDefault();
    if (!file) {
      setError('Select an MP3 or WAV file first.');
      return;
    }

    setError('');
    setUploading(true);
    setStage('Uploading audio...');
    setProgress(5);

    try {
      const healthRes = await fetch('/api/health').catch(() => null);
      const health = healthRes && healthRes.ok ? await healthRes.json() : {};

      if (health.blob_upload) {
        setStage('Uploading audio directly to cloud storage...');
        const blob = await uploadToBlob(`meetings/${Date.now()}_${file.name}`, file, {
          access: 'public',
          handleUploadUrl: '/api/blob/upload-token',
          multipart: true,
          onUploadProgress: ({ percentage }) => {
            setProgress(Math.max(5, Math.min(45, Math.round(percentage * 0.45))));
          },
        });
        setStage('Transcribing Hinglish audio & verifying claims (this takes ~45–90s)...');
        setProgress(55);

        const procRes = await fetch('/api/meetings/from-blob', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            blob_url: blob.url,
            filename: file.name,
            title,
            meeting_date: meetingDate,
          }),
        });
        if (!procRes.ok) {
          const err = await procRes.json().catch(() => ({}));
          throw new Error(err.detail || 'Cloud processing failed');
        }
        const done = await procRes.json();
        setUploading(false);
        setFile(null);
        setMode('list');
        onUploaded(done.meeting_id);
        onClose();
        return;
      }

      const form = new FormData();
      form.append('file', file, file.name);
      form.append('title', title);
      form.append('meeting_date', meetingDate);

      const res = await fetch('/api/meetings/upload', { method: 'POST', body: form });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Upload failed');
      }
      const data = await res.json();
      if (data.progress >= 100 && data.meeting_id) {
        setUploading(false);
        setFile(null);
        setMode('list');
        onUploaded(data.meeting_id);
        onClose();
        return;
      }
      const { job_id } = data;

      while (true) {
        await new Promise((r) => setTimeout(r, 1200));
        const jr = await fetch(`/api/jobs/${job_id}`);
        if (!jr.ok) throw new Error('Lost job tracking status');
        const job = await jr.json();
        setStage(job.stage);
        setProgress(job.progress || 0);
        if (job.error) throw new Error(job.error);
        if (job.progress >= 100 && job.meeting_id) {
          setUploading(false);
          setFile(null);
          setMode('list');
          onUploaded(job.meeting_id);
          onClose();
          return;
        }
      }
    } catch (err) {
      setUploading(false);
      setError(err.message || 'Processing failed');
    }
  }

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          ref={bubbleRef}
          initial={{ opacity: 0, scale: 0.9, y: -10 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.92, y: -8 }}
          transition={{ type: 'spring', stiffness: 420, damping: 28 }}
          className="absolute left-0 top-full mt-2.5 z-50 w-[min(92vw,560px)] origin-top-left rounded-2xl border border-[#D8D1C3] bg-[#F7F4EE]/98 backdrop-blur-2xl shadow-2xl shadow-[#1E1C18]/18 p-5"
        >
          <div className="flex items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="text-sm font-semibold tracking-wide text-[#1E1C18]">Meeting Gateway (V2)</h2>
              <p className="text-[11px] text-[#5C574E]">
                Switch calls or upload 30+ min Hinglish / English MP3 or WAV audio
              </p>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {!uploading && (
                <>
                  <button
                    onClick={() => setMode(mode === 'upload' ? 'list' : 'upload')}
                    className={`flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                      mode === 'upload'
                        ? 'bg-[#1E1C18] text-[#F7F4EE]'
                        : 'bg-[#C25E28] text-[#F7F4EE] hover:bg-[#A84D1D]'
                    }`}
                  >
                    <Plus className="h-3.5 w-3.5" /> {mode === 'upload' ? 'Meetings' : 'Upload'}
                  </button>
                  <button
                    onClick={onClose}
                    className="rounded-full border border-[#D8D1C3] p-1 text-[#5C574E] hover:text-[#1E1C18] hover:bg-[#E6E1D6] transition cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </>
              )}
            </div>
          </div>

          <AnimatePresence mode="wait">
            {mode === 'upload' ? (
              <motion.form
                key="upload-form"
                initial={{ opacity: 0, y: -6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.16 }}
                onSubmit={handleFileSubmit}
                className="space-y-3 pt-1"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div>
                    <label className="block text-[11px] font-medium text-[#5C574E] mb-1">Meeting Title</label>
                    <input
                      type="text"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      disabled={uploading}
                      className="w-full rounded-xl border border-[#D8D1C3] bg-[#EFECE6] px-3 py-1.5 text-xs text-[#1E1C18] focus:border-[#C25E28] focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-medium text-[#5C574E] mb-1">Meeting Date</label>
                    <input
                      type="date"
                      value={meetingDate}
                      onChange={(e) => setMeetingDate(e.target.value)}
                      disabled={uploading}
                      required
                      className="w-full rounded-xl border border-[#D8D1C3] bg-[#EFECE6] px-3 py-1.5 text-xs text-[#1E1C18] focus:border-[#C25E28] focus:outline-none"
                    />
                  </div>
                </div>

                <label className="flex flex-col items-center justify-center gap-1.5 rounded-xl border-2 border-dashed border-[#CFC8B8] bg-[#EFECE6] p-5 cursor-pointer hover:border-[#C25E28] transition">
                  <Upload className="h-5 w-5 text-[#C25E28]" />
                  <span className="text-xs text-[#1E1C18] font-medium text-center">
                    {file ? `${file.name} (${(file.size / (1024 * 1024)).toFixed(2)} MB)` : 'Drop or click to choose MP3 / WAV (30+ min)'}
                  </span>
                  <input
                    type="file"
                    accept=".mp3,.wav,.m4a,.ogg,.webm,audio/*"
                    disabled={uploading}
                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                    className="hidden"
                  />
                </label>

                {uploading && (
                  <div className="rounded-xl border border-[#D8D1C3] bg-[#EFECE6] p-3 space-y-2">
                    <div className="flex items-center justify-between text-xs text-[#1E1C18]">
                      <span className="flex items-center gap-2">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#C25E28]" />
                        {stage}
                      </span>
                      <span className="font-mono text-[#5C574E]">{progress}%</span>
                    </div>
                    <div className="h-1.5 w-full rounded-full bg-[#D8D1C3] overflow-hidden">
                      <motion.div className="h-full bg-[#C25E28]" animate={{ width: `${progress}%` }} transition={{ ease: 'easeOut', duration: 0.3 }} />
                    </div>
                  </div>
                )}

                {error && <div className="rounded-xl border border-[#E7BABA] bg-[#F7E4E4] px-3 py-2 text-xs text-[#A33030]">{error}</div>}

                <div className="flex justify-end">
                  <motion.button
                    whileTap={{ scale: 0.97 }}
                    type="submit"
                    disabled={uploading}
                    className="rounded-full bg-[#C25E28] px-4 py-1.5 text-xs font-semibold text-[#F7F4EE] hover:bg-[#A84D1D] disabled:opacity-50 cursor-pointer"
                  >
                    {uploading ? 'Processing...' : 'Transcribe & Verify'}
                  </motion.button>
                </div>
              </motion.form>
            ) : (
              <motion.div
                key="meeting-list"
                initial={{ opacity: 0, y: -6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.14 }}
                className="space-y-2 max-h-72 overflow-y-auto pr-0.5"
              >
                {meetings.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[#D8D1C3] p-5 text-center text-xs text-[#5C574E]">
                    No recordings yet. Upload an MP3/WAV above.
                  </div>
                ) : (
                  meetings.map((m) => {
                    const active = m.id === selectedId;
                    return (
                      <motion.div
                        key={m.id}
                        whileHover={{ x: 2 }}
                        className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 transition ${
                          active
                            ? 'border-[#C25E28]/50 bg-[#EFECE6]'
                            : 'border-[#D8D1C3]/70 bg-[#EFECE6]/55 hover:border-[#BEB5A3] hover:bg-[#EFECE6]'
                        }`}
                      >
                        <button
                          onClick={() => {
                            onSelectMeeting(m.id);
                            onClose();
                          }}
                          className="flex items-center gap-2.5 text-left flex-1 min-w-0 cursor-pointer"
                        >
                          <div
                            className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border ${
                              active ? 'border-[#C25E28] bg-[#C25E28]/15 text-[#9E4414]' : 'border-[#D8D1C3] bg-[#F7F4EE] text-[#8A8377]'
                            }`}
                          >
                            {active && <Check className="h-3 w-3" />}
                          </div>
                          <div className="min-w-0">
                            <div className="text-xs font-semibold text-[#1E1C18] truncate">{m.title}</div>
                            <div className="text-[10px] font-mono text-[#5C574E]">
                              {m.meeting_date} • {formatTime(m.duration_sec)} • {m.verified_count} verified
                            </div>
                          </div>
                        </button>

                        <div className="flex items-center gap-1 shrink-0">
                          {!active && selectedId && (
                            <motion.button
                              whileTap={{ scale: 0.95 }}
                              onClick={() => onCompare(m.id)}
                              disabled={comparing}
                              className="flex items-center gap-1 rounded-full border border-[#D8D1C3] bg-[#F7F4EE] px-2.5 py-1 text-[10px] font-medium text-[#1E1C18] hover:bg-[#E6E1D6] cursor-pointer"
                            >
                              <GitCompare className="h-3 w-3 text-[#C25E28]" />
                              {comparing ? 'Comparing...' : 'Compare'}
                            </motion.button>
                          )}
                          <button
                            onClick={() => onDeleteMeeting(m.id)}
                            title="Delete meeting"
                            className="rounded-full p-1 text-[#8A8377] hover:text-[#A33030] hover:bg-[#F7E4E4] transition cursor-pointer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </motion.div>
                    );
                  })
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
