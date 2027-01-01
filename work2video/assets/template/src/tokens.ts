// 深空工程暗场与实验室光学画框视觉变量（1920x1080 @ 30fps）

export const TOKENS = {
  // 深空工程暗场
  bgTop: '#101C30',
  bgMid: '#08111F',
  bgBottom: '#040A12',
  surface: '#111F32',
  surfaceRaised: '#192B42',
  line: 'rgba(180, 210, 255, 0.14)',
  lineStrong: 'rgba(180, 210, 255, 0.28)',

  // 文字层级
  ink: '#F2F7FC',
  secondary: '#B6C7DC',
  muted: '#869BB6',

  // 语义强调色
  compute: '#659BFF',    // 计算与常规基线
  offload: '#40DCC0',    // 主角突破与卸载通道
  recompute: '#FFB854',  // 重计算代价与次级对比
  danger: '#FF716C',     // 显存墙、超限、排队拥堵
  gradientW: '#F1D365',  // 延后权重梯度（全画面 <=5%）
  pipeOffload: '#A78BFA',// 对比方案（PipeOffload）

  // 论文原图白色实验台（实验室光学画框）
  paper: '#FFFFFF',
  paperFrame: '#DCE5F0',
  paperInk: '#102038',

  // 布局安全区
  safeX: 88,
  safeY: 64,
  radius: 22,
} as const;

export const FONT = {
  sans: '"PingFang SC", "Hiragino Sans GB", "SF Pro Display", "Noto Sans CJK SC", -apple-system, BlinkMacSystemFont, sans-serif',
  en: '"SF Pro Display", "Helvetica Neue", "PingFang SC", -apple-system, sans-serif',
  mono: '"SF Mono", "JetBrains Mono", Menlo, Monaco, monospace',
} as const;

export const TYPE = {
  kpi: 184,
  brand: 136,
  h1: 92,
  h2: 64,
  h3: 48,
  body: 38,
  label: 32,
  footnote: 28,
} as const;

export const MOTION = {
  panelSpring: { stiffness: 170, damping: 26, mass: 1 },
  impactSpring: { stiffness: 210, damping: 20, mass: 0.9 },
  enterFrames: 18,
  cameraFrames: 30,
  settleFrames: 12,
  dataHold: 45,
  finalHold: 60,
} as const;

export const rgbOf = (hex: string): string => {
  const h = hex.replace('#', '');
  const full = h.length === 3 ? h.split('').map((c) => c + c).join('') : h.slice(0, 6);
  const n = parseInt(full, 16);
  return `${(n >> 16) & 255},${(n >> 8) & 255},${n & 255}`;
};

export const alpha = (hex: string, a: number): string => `rgba(${rgbOf(hex)},${a})`;
