/**
 * Small pill showing a speaker label.
 *
 * Converts `SPEAKER_00` → `Speaker 1`, `SPEAKER_01` → `Speaker 2`.
 * Assigns a deterministic color per speaker so the same speaker
 * always appears with the same color.
 */

const PALETTE = [
  "#3b82f6", // blue
  "#10b981", // green
  "#f59e0b", // amber
  "#ef4444", // red
  "#8b5cf6", // violet
  "#ec4899", // pink
  "#14b8a6", // teal
  "#f97316", // orange
];

interface Props {
  speaker: string;
}

export default function SpeakerBadge({ speaker }: Props) {
  const displayName = formatSpeaker(speaker);
  const color = colorFor(speaker);

  return (
    <span
      style={{
        display: "inline-block",
        padding: "0.15rem 0.5rem",
        borderRadius: 4,
        backgroundColor: color,
        color: "white",
        fontSize: "0.75rem",
        fontWeight: 600,
        fontFamily: "system-ui, sans-serif",
        marginRight: "0.5rem",
      }}
    >
      {displayName}
    </span>
  );
}

function formatSpeaker(speaker: string): string {
  // SPEAKER_00 -> Speaker 1
  const match = speaker.match(/^SPEAKER_(\d+)$/i);
  if (match) {
    const num = parseInt(match[1], 10) + 1;
    return `Speaker ${num}`;
  }
  // Fallback: use the raw string
  return speaker;
}

function colorFor(speaker: string): string {
  // Simple hash: sum char codes, mod palette length
  let hash = 0;
  for (let i = 0; i < speaker.length; i++) {
    hash = (hash * 31 + speaker.charCodeAt(i)) | 0;
  }
  const index = Math.abs(hash) % PALETTE.length;
  return PALETTE[index];
}