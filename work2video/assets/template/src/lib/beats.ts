/** 120 BPM 整拍时间轴换算工具（30fps 下 1 拍 = 15 帧）。 */

export const beatToFrame = (beat: number, fps = 30, bpm = 120): number =>
  Math.round((beat * fps * 60) / bpm);

export const frameToBeat = (frame: number, fps = 30, bpm = 120): number =>
  (frame * bpm) / (fps * 60);

export const beatPulse = (frame: number, fps = 30, bpm = 120): number => {
  const beatFrames = (fps * 60) / bpm;
  const phase = ((frame % beatFrames) + beatFrames) % beatFrames;
  return Math.exp(-(phase / beatFrames) * 5.0);
};
