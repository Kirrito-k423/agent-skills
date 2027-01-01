import React from 'react';
import { Audio, staticFile } from 'remotion';

export type AudioBusProps = {
  bgm: boolean;
  hasSfx?: boolean;
};

/** 单时间轴双版本音频总线：通过 inputProps.bgm 在带配乐版与纯音效版间一键切换。 */
export const AudioBus: React.FC<AudioBusProps> = ({ bgm, hasSfx = true }) => {
  return (
    <>
      {hasSfx && <Audio src={staticFile('audio/sfx.wav')} />}
      {bgm && <Audio src={staticFile('audio/bgm.wav')} />}
    </>
  );
};
