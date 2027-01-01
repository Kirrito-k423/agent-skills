import React from 'react';
import { useCurrentFrame } from 'remotion';
import { EASE, ramp } from '../lib/motion';
import { FONT, TOKENS } from '../tokens';

/** 面向中文短句的稳重掩膜升起揭示（不做逐字乱跳）。 */
export const TextReveal: React.FC<{
  text: string;
  start?: number;
  dur?: number;
  fontSize?: number;
  fontWeight?: number;
  color?: string;
  align?: 'left' | 'center' | 'right';
  style?: React.CSSProperties;
}> = ({
  text,
  start = 0,
  dur = 18,
  fontSize = 88,
  fontWeight = 700,
  color = TOKENS.ink,
  align = 'left',
  style,
}) => {
  const frame = useCurrentFrame();
  const lines = text.split('\n');

  return (
    <div style={{ textAlign: align, ...style }}>
      {lines.map((line, idx) => {
        const p = ramp(frame, start + idx * 6, dur, EASE.snappy);
        return (
          <div
            key={idx}
            style={{
              overflow: 'hidden',
              paddingBottom: Math.round(fontSize * 0.14),
              marginBottom: Math.round(-fontSize * 0.08),
            }}
          >
            <div
              style={{
                fontFamily: FONT.sans,
                fontSize,
                fontWeight,
                lineHeight: 1.12,
                letterSpacing: fontSize >= 72 ? '-0.02em' : '-0.01em',
                color,
                transform: `translateY(${(1 - p) * 105}%)`,
                opacity: Math.min(1, p * 1.4),
              }}
            >
              {line}
            </div>
          </div>
        );
      })}
    </div>
  );
};
