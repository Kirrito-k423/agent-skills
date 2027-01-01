import React from 'react';
import { AbsoluteFill } from 'remotion';
import { FONT, TOKENS, alpha } from '../tokens';

export type StageProps = {
  accent?: string;
  secondaryAccent?: string;
  gridOpacity?: number;
  lightX?: number;
  lightY?: number;
  dim?: number;
  kicker?: string;
  footerLeft?: string;
  footerRight?: string;
  children?: React.ReactNode;
};

/** 深空工程舞台：三段纵向渐变 + 微弱结构网格 + 顶光与辅光 + 柔和暗角 + 底部证据栏。 */
export const Stage: React.FC<StageProps> = ({
  accent = TOKENS.compute,
  secondaryAccent = TOKENS.offload,
  gridOpacity = 0.055,
  lightX = 0.48,
  lightY = 0.12,
  dim = 0,
  kicker,
  footerLeft,
  footerRight,
  children,
}) => {
  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(180deg, ${TOKENS.bgTop} 0%, ${TOKENS.bgMid} 52%, ${TOKENS.bgBottom} 100%)`,
        fontFamily: FONT.sans,
        color: TOKENS.ink,
        overflow: 'hidden',
      }}
    >
      {/* 主光与辅光（恒定光场，避免双幕镜头静止保持期内背景微颤） */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            `radial-gradient(ellipse 56% 52% at ${lightX * 100}% ${lightY * 100}%, ${alpha(accent, 0.24)} 0%, ${alpha(accent, 0)} 72%), ` +
            `radial-gradient(ellipse 46% 42% at 86% 88%, ${alpha(secondaryAccent, 0.14)} 0%, ${alpha(secondaryAccent, 0)} 70%)`,
          pointerEvents: 'none',
        }}
      />

      {/* 精密工程微网格 */}
      {gridOpacity > 0 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            opacity: gridOpacity,
            backgroundImage:
              'linear-gradient(to right, rgba(190,215,255,0.6) 1px, transparent 1px), ' +
              'linear-gradient(to bottom, rgba(190,215,255,0.6) 1px, transparent 1px)',
            backgroundSize: '80px 80px',
            pointerEvents: 'none',
          }}
        />
      )}

      {/* 柔和暗角 */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse 76% 74% at 50% 48%, rgba(4,10,18,0) 48%, rgba(2,6,12,0.58) 100%)',
          pointerEvents: 'none',
        }}
      />

      {dim > 0 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: `rgba(4, 10, 18, ${dim})`,
            pointerEvents: 'none',
          }}
        />
      )}

      {/* 内容层 */}
      <div style={{ position: 'absolute', inset: 0 }}>{children}</div>

      {/* 顶栏小标（严格落于上下 64px 安全区内） */}
      {kicker && (
        <div
          style={{
            position: 'absolute',
            top: TOKENS.safeY,
            left: TOKENS.safeX,
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            fontSize: 35,
            fontWeight: 600,
            letterSpacing: '0.03em',
            lineHeight: 1.1,
            color: TOKENS.secondary,
            pointerEvents: 'none',
          }}
        >
          <span
            style={{
              width: 10,
              height: 10,
              borderRadius: 3,
              background: accent,
              boxShadow: `0 0 12px ${alpha(accent, 0.8)}`,
            }}
          />
          <span>{kicker}</span>
        </div>
      )}

      {/* 底部证据口径条（严格落于底部 64px 安全区内且 ≥32px 必读标准） */}
      {(footerLeft || footerRight) && (
        <div
          style={{
            position: 'absolute',
            left: TOKENS.safeX,
            right: TOKENS.safeX,
            bottom: TOKENS.safeY,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            fontFamily: FONT.mono,
            fontSize: 35,
            lineHeight: 1.1,
            color: TOKENS.secondary,
            letterSpacing: '0.01em',
            whiteSpace: 'nowrap',
            pointerEvents: 'none',
          }}
        >
          <span>{footerLeft ?? ''}</span>
          <span>{footerRight ?? ''}</span>
        </div>
      )}
    </AbsoluteFill>
  );
};
