#!/usr/bin/env node
/**
 * work2video 统一打包、单浏览器批量静帧抽检与双版本（像素 100% 同一视频轨 + 统一 FFmpeg 零滞后 AAC 封装）成片渲染脚本。
 *
 * 用法：
 *   node render.mjs --project <工程目录> [--stills auto|30,90,...] [--render both|bgm|sfx]
 *                   [--bundle-dir build] [--browser auto|<路径>] [--concurrency <N>] [--reuse-bundle]
 */

import { spawn } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';

const ALLOWED_RENDER_MODES = new Set(['', 'both', 'bgm', 'sfx']);

function printHelp() {
  console.log(`用法：node render.mjs --project <工程目录> [选项]

选项：
  -h, --help                显示此帮助信息并退出
  --project <目录>          Remotion 视频工程根目录（必填）
  --stills <auto|帧号列表>  批量抽取 QA 静帧（如 auto 或 30,90,420）
  --render <both|bgm|sfx>   渲染成片：单次无声编码视频轨 + FFmpeg 统一零滞后封装 mix.wav / sfx.wav
  --bundle-dir <目录>       打包产物目录，默认 build
  --reuse-bundle            复用已有 bundle，跳过重新打包
  --browser <auto|路径>     指定 Chrome / chrome-headless-shell 可执行路径
  --concurrency <数量>      渲染并发数（正整数，默认自动）
`);
}

function parseArgs(argv) {
  const opts = {
    project: '',
    stills: '',
    render: '',
    bundleDir: 'build',
    reuseBundle: false,
    browser: 'auto',
    concurrency: undefined,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '-h' || a === '--help') {
      printHelp();
      process.exit(0);
    } else if (a === '--project' && i + 1 < argv.length) {
      opts.project = argv[++i];
    } else if (a.startsWith('--project=')) {
      opts.project = a.slice('--project='.length);
    } else if (a === '--stills' && i + 1 < argv.length) {
      opts.stills = argv[++i];
    } else if (a.startsWith('--stills=')) {
      opts.stills = a.slice('--stills='.length);
    } else if (a === '--render' && i + 1 < argv.length) {
      opts.render = argv[++i];
    } else if (a.startsWith('--render=')) {
      opts.render = a.slice('--render='.length);
    } else if (a === '--bundle-dir' && i + 1 < argv.length) {
      opts.bundleDir = argv[++i];
    } else if (a.startsWith('--bundle-dir=')) {
      opts.bundleDir = a.slice('--bundle-dir='.length);
    } else if (a === '--reuse-bundle') {
      opts.reuseBundle = true;
    } else if (a === '--browser' && i + 1 < argv.length) {
      opts.browser = argv[++i];
    } else if (a.startsWith('--browser=')) {
      opts.browser = a.slice('--browser='.length);
    } else if (a === '--concurrency' && i + 1 < argv.length) {
      opts.concurrency = Number(argv[++i]);
    } else if (a.startsWith('--concurrency=')) {
      opts.concurrency = Number(a.slice('--concurrency='.length));
    } else {
      throw new Error(`未知参数：${a}`);
    }
  }
  if (!opts.project) {
    throw new Error('缺少必填参数：--project <工程目录>');
  }
  if (!opts.stills && !opts.render) {
    throw new Error('请至少指定 --stills 或 --render 之一。');
  }
  if (!ALLOWED_RENDER_MODES.has(opts.render)) {
    throw new Error(`无效的 --render 模式：${opts.render}（仅允许 both、bgm、sfx）`);
  }
  if (opts.concurrency !== undefined && (!Number.isInteger(opts.concurrency) || opts.concurrency <= 0)) {
    throw new Error(`无效的 --concurrency 并发数：${opts.concurrency}（必须为正整数）`);
  }
  return opts;
}

function validateOutputBaseName(name) {
  if (!name || typeof name !== 'string' || /[/\\]/.test(name) || name.includes('..') || name.trim() !== name) {
    throw new Error(`非法输出基名 outputBaseName：${JSON.stringify(name)}`);
  }
  return name;
}

function detectBrowser(browserArg) {
  if (browserArg && browserArg !== 'auto') {
    return { executable: browserArg, chromeMode: browserArg.includes('headless-shell') ? 'headless-shell' : 'chrome-for-testing' };
  }
  if (process.env.REMOTION_BROWSER_EXECUTABLE && fs.existsSync(process.env.REMOTION_BROWSER_EXECUTABLE)) {
    const p = process.env.REMOTION_BROWSER_EXECUTABLE;
    return { executable: p, chromeMode: p.includes('headless-shell') ? 'headless-shell' : 'chrome-for-testing' };
  }
  const home = os.homedir();
  const tag = os.platform() === 'darwin' ? (os.arch() === 'arm64' ? 'mac-arm64' : 'mac-x64') : 'linux64';
  const cachedShell = path.join(home, '.cache', 'remotion', 'chrome-headless-shell', tag, `chrome-headless-shell-${tag}`, 'chrome-headless-shell');
  if (fs.existsSync(cachedShell)) {
    return { executable: cachedShell, chromeMode: 'headless-shell' };
  }
  return { executable: undefined, chromeMode: 'headless-shell' };
}

function findBundledFfmpeg(projectDir) {
  const remotionDir = path.join(projectDir, 'node_modules', '@remotion');
  if (fs.existsSync(remotionDir)) {
    for (const entry of fs.readdirSync(remotionDir)) {
      if (entry.startsWith('compositor-')) {
        const bin = path.join(remotionDir, entry, process.platform === 'win32' ? 'ffmpeg.exe' : 'ffmpeg');
        if (fs.existsSync(bin)) return bin;
      }
    }
  }
  return 'ffmpeg';
}

function muxVideoWithWav(projectDir, videoOnlyMp4, wavPath, outMp4, label) {
  const ffmpegBin = findBundledFfmpeg(projectDir);
  const env = { ...process.env };
  if (path.isAbsolute(ffmpegBin)) {
    const dir = path.dirname(ffmpegBin);
    env.DYLD_LIBRARY_PATH = env.DYLD_LIBRARY_PATH ? `${dir}:${env.DYLD_LIBRARY_PATH}` : dir;
    env.LD_LIBRARY_PATH = env.LD_LIBRARY_PATH ? `${dir}:${env.LD_LIBRARY_PATH}` : dir;
  }
  return new Promise((resolve, reject) => {
    const args = [
      '-y',
      '-hide_banner',
      '-loglevel',
      'error',
      '-i',
      videoOnlyMp4,
      '-i',
      wavPath,
      '-map',
      '0:v:0',
      '-map',
      '1:a:0',
      '-c:v',
      'copy',
      '-c:a',
      'aac',
      '-b:a',
      '192k',
      '-ar',
      '48000',
      '-ac',
      '2',
      '-movflags',
      '+faststart',
      outMp4,
    ];
    const child = spawn(ffmpegBin, args, { env, stdio: 'inherit' });
    child.once('error', reject);
    child.once('close', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`封装${label} MP4 失败，退出码：${code}`));
    });
  });
}

function cleanPngsInDir(dirPath) {
  if (!fs.existsSync(dirPath)) return;
  for (const name of fs.readdirSync(dirPath)) {
    if (name.endsWith('.png')) {
      fs.unlinkSync(path.join(dirPath, name));
    }
  }
}

function runBundle(projectDir, projectRequire, entryFile, outBundleDir) {
  const cliPkgPath = projectRequire.resolve('@remotion/cli/package.json');
  const cliPkg = projectRequire(cliPkgPath);
  const cliBin = path.resolve(path.dirname(cliPkgPath), cliPkg.bin.remotion);
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [cliBin, 'bundle', entryFile, `--out-dir=${outBundleDir}`], {
      cwd: projectDir,
      stdio: 'inherit',
    });
    child.once('error', reject);
    child.once('close', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`Remotion 打包失败，退出码：${code}`));
    });
  });
}

function collectStillJobs(stillsArg, shotsSpec, totalFrames) {
  if (stillsArg === 'auto') {
    const jobs = [];
    for (const shot of shotsSpec.shots) {
      const frames = Array.isArray(shot.qaFrames) && shot.qaFrames.length > 0
        ? shot.qaFrames
        : [
            shot.from + Math.round(shot.duration * 0.25),
            shot.from + Math.round(shot.duration * 0.6),
            Math.max(shot.from, shot.from + shot.duration - 15),
          ];
      for (const f of frames) {
        const clamped = Math.max(0, Math.min(totalFrames - 1, Math.round(f)));
        jobs.push({ frame: clamped, file: `${shot.id}_f${String(clamped).padStart(4, '0')}.png` });
      }
    }
    return jobs;
  }
  return stillsArg.split(',').map((raw) => {
    const f = Number(raw.trim());
    if (!Number.isInteger(f) || f < 0) {
      throw new Error(`无效帧号：${raw}`);
    }
    return { frame: Math.min(totalFrames - 1, f), file: `frame_f${String(f).padStart(4, '0')}.png` };
  });
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const projectDir = path.resolve(process.cwd(), opts.project);
  const projectSpec = JSON.parse(fs.readFileSync(path.join(projectDir, 'spec', 'project.json'), 'utf8'));
  const shotsSpec = JSON.parse(fs.readFileSync(path.join(projectDir, 'spec', 'shots.json'), 'utf8'));

  const projectRequire = createRequire(path.join(projectDir, 'package.json'));
  const { openBrowser, selectComposition, renderStill, renderMedia } = projectRequire('@remotion/renderer');

  const bundleDir = path.resolve(projectDir, opts.bundleDir);
  const entryFile = path.join(projectDir, 'src', 'index.ts');
  const hasBundle = fs.existsSync(path.join(bundleDir, 'index.html')) && fs.existsSync(path.join(bundleDir, 'bundle.js'));

  if (!opts.reuseBundle || !hasBundle) {
    console.log(`正在打包 Remotion 工程 -> ${path.relative(projectDir, bundleDir) || 'build'}`);
    const t0 = performance.now();
    await runBundle(projectDir, projectRequire, entryFile, bundleDir);
    console.log(`打包完成，耗时 ${((performance.now() - t0) / 1000).toFixed(2)}s`);
  } else {
    console.log(`复用已有打包目录：${path.relative(projectDir, bundleDir) || 'build'}`);
  }

  const browserSpec = detectBrowser(opts.browser);
  const browser = await openBrowser('chrome', {
    chromeMode: browserSpec.chromeMode,
    ...(browserSpec.executable ? { browserExecutable: browserSpec.executable } : {}),
  });

  const compId = projectSpec.id || 'WorkFilm';
  const outDir = path.join(projectDir, 'out');
  fs.mkdirSync(outDir, { recursive: true });

  try {
    if (opts.stills) {
      const jobs = collectStillJobs(opts.stills, shotsSpec, projectSpec.totalFrames);
      const qaDir = path.join(outDir, 'qa', 'stills');
      fs.mkdirSync(qaDir, { recursive: true });
      cleanPngsInDir(qaDir);
      const composition = await selectComposition({
        serveUrl: bundleDir,
        id: compId,
        inputProps: { bgm: true },
        puppeteerInstance: browser,
      });
      const t0 = performance.now();
      for (const job of jobs) {
        const outFile = path.join(qaDir, job.file);
        await renderStill({
          composition,
          serveUrl: bundleDir,
          output: outFile,
          frame: job.frame,
          inputProps: { bgm: true },
          puppeteerInstance: browser,
        });
        console.log(`  [静帧] ${job.file} (第 ${job.frame} 帧)`);
      }
      console.log(`单浏览器批量抽取 ${jobs.length} 张静帧完成，总耗时 ${((performance.now() - t0) / 1000).toFixed(2)}s`);
    }

    if (opts.render) {
      const baseName = validateOutputBaseName(projectSpec.outputBaseName || 'WorkFilm');
      const mainMp4 = path.join(outDir, `${baseName}.mp4`);
      const sfxMp4 = path.join(outDir, `${baseName}-sfx.mp4`);
      const mixWav = path.join(projectDir, 'public', 'audio', 'mix.wav');
      const sfxWav = path.join(projectDir, 'public', 'audio', 'sfx.wav');

      if ((opts.render === 'both' || opts.render === 'bgm') && !fs.existsSync(mixWav)) {
        throw new Error('未找到主混音母轨 public/audio/mix.wav，请先运行 scripts/synth_audio.py。');
      }
      if ((opts.render === 'both' || opts.render === 'sfx') && !fs.existsSync(sfxWav)) {
        throw new Error('未找到纯音效母轨 public/audio/sfx.wav，请先运行 scripts/synth_audio.py。');
      }

      // 统一先渲染一次无声 H.264 视频轨，再用 FFmpeg 同路径封装 mix.wav / sfx.wav，确保双版本视频流比特级一致且 AAC 零滞后
      const tmpVideoMp4 = path.join(outDir, `.${baseName}-video.tmp.mp4`);
      try {
        const t0 = performance.now();
        console.log(`正在编码共享 H.264 视频轨 -> out/.${baseName}-video.tmp.mp4`);
        const composition = await selectComposition({
          serveUrl: bundleDir,
          id: compId,
          inputProps: { bgm: true },
          puppeteerInstance: browser,
        });
        await renderMedia({
          composition,
          serveUrl: bundleDir,
          codec: 'h264',
          muted: true,
          outputLocation: tmpVideoMp4,
          inputProps: { bgm: true },
          puppeteerInstance: browser,
          ...(opts.concurrency ? { concurrency: opts.concurrency } : {}),
        });
        console.log(`视频轨编码完成，耗时 ${((performance.now() - t0) / 1000).toFixed(2)}s`);

        if (opts.render === 'both' || opts.render === 'bgm') {
          const tm = performance.now();
          console.log(`正在通过统一 FFmpeg 封装带配乐完整版 -> out/${baseName}.mp4`);
          await muxVideoWithWav(projectDir, tmpVideoMp4, mixWav, mainMp4, '带配乐完整版');
          console.log(`完成带配乐完整版，耗时 ${((performance.now() - tm) / 1000).toFixed(2)}s`);
        }

        if (opts.render === 'both' || opts.render === 'sfx') {
          const ts = performance.now();
          console.log(`正在通过统一 FFmpeg 封装纯音效版 -> out/${baseName}-sfx.mp4`);
          await muxVideoWithWav(projectDir, tmpVideoMp4, sfxWav, sfxMp4, '纯音效版');
          console.log(`完成纯音效版（视频流比特级一致、零滞后封装），耗时 ${((performance.now() - ts) / 1000).toFixed(2)}s`);
        }
      } finally {
        if (fs.existsSync(tmpVideoMp4)) {
          fs.unlinkSync(tmpVideoMp4);
        }
      }

      const posterFrame = Number.isInteger(projectSpec.posterFrame)
        ? projectSpec.posterFrame
        : Math.max(0, projectSpec.totalFrames - 30);
      const posterPath = path.join(outDir, `${baseName}-poster.png`);
      const posterComp = await selectComposition({
        serveUrl: bundleDir,
        id: compId,
        inputProps: { bgm: true },
        puppeteerInstance: browser,
      });
      await renderStill({
        composition: posterComp,
        serveUrl: bundleDir,
        output: posterPath,
        frame: posterFrame,
        inputProps: { bgm: true },
        puppeteerInstance: browser,
      });
      console.log(`已输出封面静帧：out/${baseName}-poster.png (第 ${posterFrame} 帧)`);
    }
  } finally {
    await browser.close({ silent: true });
  }
}

main().catch((err) => {
  console.error(`错误：${err instanceof Error ? err.message : String(err)}`);
  process.exit(1);
});
