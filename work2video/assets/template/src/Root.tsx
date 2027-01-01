import React from 'react';
import { Composition } from 'remotion';
import projectSpec from '../spec/project.json';
import { Film } from './Film';

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id={projectSpec.id}
      component={Film}
      durationInFrames={projectSpec.totalFrames}
      fps={projectSpec.fps}
      width={projectSpec.width}
      height={projectSpec.height}
      defaultProps={{ bgm: true }}
    />
  );
};
