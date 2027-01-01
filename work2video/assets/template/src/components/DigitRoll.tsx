import React from 'react';
import { useCurrentFrame } from 'remotion';
import { EASE, ramp } from '../lib/motion';
import { FONT, TOKENS } from '../tokens';

/** 等宽数字短滚精停组件：严格锁定最终真实值，避免中间数字停留过久造成误读。 */
export const DigitRoll: React.FC<{
  from?: number;
  to: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  start?: number;
  dur?: number;
  fontSize?: number;
  color?: string;
  style?: React.CSSProperties;
}> = ({
  from = 0,
  to,
  decimals = 2,
  prefix = '',
  suffix = '',
  start = 0,
  dur = 20,
  fontSize = 180,
  color = TOKENS.offload,
  style,
}) => {
  const frame = useCurrentFrame();
  const p = ramp(frame, start, dur, EASE.snappy);
  const current = p >= 0.999 ? to : from + (to - from) * p;
  const formatted = current.toFixed(decimals);

  return (
    <span
      style={{
        fontFamily: FONT.mono,
        fontSize,
        fontWeight: 700,
        lineHeight: 1.0,
        letterSpacing: '-0.03em',
        fontVariantNumeric: 'tabular-nums',
        color,
        ...style,
      }}
    >
      {prefix}
      {formatted}
      {suffix}
    </span>
  );
};
