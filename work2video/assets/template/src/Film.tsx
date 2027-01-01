import React from 'react';
import { AbsoluteFill, Sequence } from 'remotion';
import shotsSpec from '../spec/shots.json';
import { AudioBus } from './components/AudioBus';
import { ExampleScene } from './scenes/ExampleScene';

export type FilmProps = {
  bgm: boolean;
};

const SCENE_MAP: Record<string, React.FC> = {
  S01: ExampleScene,
};

export const Film: React.FC<FilmProps> = ({ bgm }) => {
  return (
    <AbsoluteFill style={{ backgroundColor: '#040A12' }}>
      {shotsSpec.shots.map((shot) => {
        const SceneComponent = SCENE_MAP[shot.id] ?? ExampleScene;
        return (
          <Sequence key={shot.id} from={shot.from} durationInFrames={shot.duration}>
            <SceneComponent />
          </Sequence>
        );
      })}
      <AudioBus bgm={bgm} hasSfx />
    </AbsoluteFill>
  );
};
