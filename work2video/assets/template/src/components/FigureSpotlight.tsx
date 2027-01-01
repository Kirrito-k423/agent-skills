import React from 'react';
import { Img, staticFile, useCurrentFrame } from 'remotion';
import { EASE, mix, ramp } from '../lib/motion';
import { FONT, TOKENS, alpha } from '../tokens';

export type SpotlightRegion = {
  /** 相对图纸自身的归一化框 [x, y, w, h]，范围 0..1 */
  x: number;
  y: number;
  w: number;
  h: number;
  color: string;
  label: string;
  start: number;
  end: number;
  /** 标签位置 */
  labelPos?: 'top' | 'bottom';
  /** 是否在图内绘制浮动标签；当图外已有侧栏解读卡时设为 false 以避免遮挡原图文字 */
  showLabel?: boolean;
};

/** 实验室光学画框：将白底论文矢量原图自然融入深空工程暗场，支持侧倾入场回正与同坐标局部聚光。 */
export const FigureSpotlight: React.FC<{
  src: string;
  width: number;
  height: number;
  caption?: string;
  enterStart?: number;
  enterDur?: number;
  regions?: SpotlightRegion[];
  style?: React.CSSProperties;
}> = ({
  src,
  width,
  height,
  caption,
  enterStart = 0,
  enterDur = 26,
  regions = [],
  style,
}) => {
  const frame = useCurrentFrame();
  const enterP = ramp(frame, enterStart, enterDur, EASE.snappy);
  const settleP = ramp(frame, enterStart + 10, 22, EASE.smooth);
  const tiltDeg = mix(-7, 0, settleP);
  const slideX = mix(90, 0, enterP);
  const glowP = ramp(frame, Math.max(0, enterStart - 8), 20, EASE.out);

  // 计算当前处于激活态的聚光框
  const activeRegions = regions
    .map((r) => {
      const inP = ramp(frame, r.start, 10, EASE.snappy);
      const outP = frame > r.end ? 1 - ramp(frame, r.end, 10, EASE.out) : 1;
      return { ...r, weight: inP * outP };
    })
    .filter((r) => r.weight > 0.02);

  const maxDim = activeRegions.reduce((acc, r) => Math.max(acc, r.weight), 0);

  return (
    <div
      style={{
        position: 'relative',
        width: width + 88,
        perspective: 1600,
        ...style,
      }}
    >
      {/* 第 2 层：图纸背后冷白柔和面光，缓冲暗场与白底图反差 */}
      <div
        style={{
          position: 'absolute',
          inset: -52,
          borderRadius: 48,
          background: `radial-gradient(ellipse 68% 68% at 50% 50%, rgba(226,238,255,${(0.32 * glowP).toFixed(3)}) 0%, rgba(226,238,255,0) 74%)`,
          pointerEvents: 'none',
        }}
      />

      {/* 第 3 层：磨砂金属外框 */}
      <div
        style={{
          position: 'relative',
          padding: 16,
          borderRadius: 24,
          background: `linear-gradient(145deg, ${TOKENS.paperFrame}, #B8C7D9)`,
          border: '1px solid rgba(255,255,255,0.85)',
          boxShadow: '0 28px 68px rgba(0, 4, 12, 0.65), inset 0 1px 0 rgba(255,255,255,0.9)',
          opacity: Math.min(1, enterP * 1.5),
          transform: `translateX(${slideX.toFixed(1)}px) rotateY(${tiltDeg.toFixed(2)}deg)`,
          transformStyle: 'preserve-3d',
        }}
      >
        {/* 第 4 层：纯白原生论文图纸，保持原始色彩和黑字锐度 */}
        <div
          style={{
            position: 'relative',
            background: TOKENS.paper,
            borderRadius: 14,
            padding: 28,
            overflow: 'hidden',
          }}
        >
          <div style={{ position: 'relative', width, height }}>
            <Img
              src={staticFile(src)}
              style={{
                width,
                height,
                display: 'block',
                objectFit: 'contain',
              }}
            />

            {/* 第 5 层：同坐标系半透明遮罩 + 局部高亮框 */}
            {maxDim > 0.02 && (
              <svg
                width={width}
                height={height}
                viewBox={`0 0 ${width} ${height}`}
                style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}
              >
                <defs>
                  <mask id="w2v-spot-mask">
                    <rect x={0} y={0} width={width} height={height} fill="white" />
                    {activeRegions.map((r, i) => (
                      <rect
                        key={i}
                        x={r.x * width}
                        y={r.y * height}
                        width={r.w * width}
                        height={r.h * height}
                        rx={12}
                        fill="black"
                      />
                    ))}
                  </mask>
                </defs>
                <rect
                  x={0}
                  y={0}
                  width={width}
                  height={height}
                  fill={`rgba(12, 22, 38, ${(0.34 * maxDim).toFixed(3)})`}
                  mask="url(#w2v-spot-mask)"
                />
                {activeRegions.map((r, i) => (
                  <rect
                    key={i}
                    x={r.x * width}
                    y={r.y * height}
                    width={r.w * width}
                    height={r.h * height}
                    rx={12}
                    fill="none"
                    stroke={r.color}
                    strokeWidth={5}
                    opacity={r.weight}
                  />
                ))}
              </svg>
            )}

            {/* 聚光区伴随大字标注（可按需关闭以防遮挡原图内部标签） */}
            {activeRegions
              .filter((r) => r.showLabel !== false && Boolean(r.label))
              .map((r, i) => {
              const cx = (r.x + r.w / 2) * width;
              const topY = r.labelPos === 'bottom' ? (r.y + r.h) * height + 12 : Math.max(4, r.y * height - 56);
              return (
                <div
                  key={i}
                  style={{
                    position: 'absolute',
                    left: Math.max(8, Math.min(width - 380, cx - 180)),
                    top: Math.min(height - 56, topY),
                    padding: '8px 18px',
                    borderRadius: 10,
                    background: '#0F1C30',
                    border: `3px solid ${r.color}`,
                    color: '#F6FAFF',
                    fontFamily: FONT.sans,
                    fontSize: 32,
                    fontWeight: 700,
                    whiteSpace: 'nowrap',
                    boxShadow: `0 8px 24px ${alpha('#000000', 0.4)}`,
                    opacity: r.weight,
                  }}
                >
                  {r.label}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {caption && (
        <div
          style={{
            marginTop: 18,
            textAlign: 'center',
            fontFamily: FONT.mono,
            fontSize: 30,
            color: TOKENS.secondary,
            opacity: enterP,
          }}
        >
          {caption}
        </div>
      )}
    </div>
  );
};
