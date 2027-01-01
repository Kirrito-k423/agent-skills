import React from 'react';
import projectSpec from '../../spec/project.json';
import { Stage } from '../components/Stage';
import { TextReveal } from '../components/TextReveal';
import { TOKENS, TYPE } from '../tokens';

export const ExampleScene: React.FC = () => {
  return (
    <Stage
      accent={TOKENS.offload}
      kicker="work2video 模板工程"
      footerLeft={projectSpec.evidenceLabel}
      footerRight="1920×1080 · 30fps · 120 BPM"
    >
      <div
        style={{
          position: 'absolute',
          left: TOKENS.safeX,
          right: TOKENS.safeX,
          top: 320,
        }}
      >
        <TextReveal text={projectSpec.title} start={12} fontSize={TYPE.brand} color={TOKENS.ink} />
        <TextReveal
          text={projectSpec.subtitle}
          start={32}
          fontSize={TYPE.h2}
          fontWeight={500}
          color={TOKENS.secondary}
          style={{ marginTop: 28 }}
        />
      </div>
    </Stage>
  );
};
