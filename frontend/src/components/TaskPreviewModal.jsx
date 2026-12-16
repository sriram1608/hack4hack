import { useState } from 'react';
import { Check, Copy, Download, Mail, MessageSquare, X } from 'lucide-react';
import { formatTime } from '../utils/format';

export default function TaskPreviewModal({ item, meetingTitle, onClose }) {
  const [channel, setChannel] = useState('whatsapp');
  const [copied, setCopied] = useState(false);

  if (!item) return null;

  const owner = item.owner || 'Team Member';
  const deadline = item.resolved_date || item.raw_deadline || 'TBD';
  const timestamp = formatTime(item.start_sec);

  const messageText =
    channel === 'whatsapp'
      ? `Hi ${owner}, action item from *${meetingTitle}*:\n• *Task:* ${item.summary}\n• *Deadline:* ${deadline}${
          item.raw_deadline ? ` (said "${item.raw_deadline}")` : ''
        }\n• *Verified Quote (${timestamp}):* "${item.exact_quote}"`
      : `Subject: Action Item from ${meetingTitle} (Due: ${deadline})\n\nHi ${owner},\n\nAssigned Task: ${item.summary}\nDeadline: ${deadline}${
          item.raw_deadline ? ` (from "${item.raw_deadline}")` : ''
        }\n\nVerified Audio Evidence [${timestamp}]:\n"${item.exact_quote}"\n\nAttached: evidence_item_${item.id}.mp3`;

  function handleCopy() {
    navigator.clipboard?.writeText(messageText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1E1C18]/30 backdrop-blur-xs p-4">
      <div className="w-full max-w-lg rounded-2xl border border-[#D8D1C3] bg-[#F7F4EE] p-6 shadow-2xl space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold text-[#1E1C18]">Send Owner Task with Evidence Clip</h3>
          <button onClick={onClose} className="text-[#5C574E] hover:text-[#1E1C18] cursor-pointer">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex gap-2">
          <button
            onClick={() => setChannel('whatsapp')}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer border ${
              channel === 'whatsapp'
                ? 'bg-[#E3F0E8] text-[#1F6E43] border-[#B9DEC7]'
                : 'bg-[#EFECE6] text-[#5C574E] border-[#D8D1C3]'
            }`}
          >
            <MessageSquare className="h-3.5 w-3.5" /> WhatsApp Mock
          </button>
          <button
            onClick={() => setChannel('email')}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer border ${
              channel === 'email'
                ? 'bg-[#E5ECF6] text-[#2B508E] border-[#C6D5EB]'
                : 'bg-[#EFECE6] text-[#5C574E] border-[#D8D1C3]'
            }`}
          >
            <Mail className="h-3.5 w-3.5" /> Email Mock
          </button>
        </div>

        <pre className="whitespace-pre-wrap rounded-xl border border-[#D8D1C3] bg-[#EFECE6] p-4 text-xs text-[#1E1C18] font-sans leading-relaxed">
          {messageText}
        </pre>

        <div className="rounded-xl border border-[#D8D1C3] bg-[#EFECE6] p-3 space-y-2">
          <div className="flex items-center justify-between text-xs text-[#5C574E]">
            <span>Evidence Audio Clip ({timestamp})</span>
            <a
              href={`/api/items/${item.id}/clip`}
              download={`evidence_item_${item.id}.mp3`}
              className="flex items-center gap-1 text-[#9E4414] hover:underline font-medium"
            >
              <Download className="h-3.5 w-3.5" /> Download MP3 Clip
            </a>
          </div>
          <audio controls src={`/api/items/${item.id}/clip`} className="w-full h-8" />
        </div>

        <div className="flex justify-end gap-2">
          <button
            onClick={handleCopy}
            className="flex items-center gap-1.5 rounded-lg bg-[#C25E28] px-4 py-2 text-xs font-semibold text-[#F7F4EE] hover:bg-[#A84D1D] cursor-pointer"
          >
            {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? 'Copied!' : 'Copy Message'}
          </button>
        </div>
      </div>
    </div>
  );
}
