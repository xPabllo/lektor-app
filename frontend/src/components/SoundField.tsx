import { useContext, useEffect, useRef } from "react";
import { PlaybackLevel } from "../playbackLevel";

// A floating sheet of points with a travelling ripple and a tighter second fold.
// Additive light at grazing angles makes the ridges appear brighter than the valleys.
function paint(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  time: number,
  x: number,
  y: number,
  pulse: number,
  level: number,
  opening: number,
) {
  const { sin, cos } = Math;
  const rows = Math.min(88, Math.max(42, Math.round(height / 3.6)));
  const cols = Math.min(352, Math.round(width / 3.2));
  ctx.clearRect(0, 0, width, height);
  ctx.globalCompositeOperation = "lighter";
  const shift = 0.36 * sin(time * 0.74) + level * 0.21;
  const twist = 0.4 * cos(time * 0.51) + level * 0.85;
  const cursor = 0.06 * pulse;
  const step = width / cols;
  for (let j = 0; j <= rows; j++) {
    const v = j / rows,
      z = v - 0.5;
    const hue = 0.5 + 0.5 * cos(6 * v + time * 0.22);
    ctx.fillStyle =
      "rgb(255," +
      Math.round(52 + hue * 86 + level * 36) +
      "," +
      Math.round(12 + hue * 51 + level * 18) +
      ")";
    const strength =
      0.55 + 0.35 * cos(z * 5.2) + 0.11 * sin(v * 10 + time) + level * 0.17;
    const size = 1.04 + v * 1.16;
    const fold = z * (2.4 + twist);
    const phase = sin(z * 4.8 + time * 0.62) * 0.7;
    for (let i = 0; i < cols + 3; i++) {
      const u = i / cols;
      const a = u * 14.8 - 1.47 + fold + shift;
      const swell = 0.34 + 0.66 * Math.min(1, u * 1.85);
      const carrier =
        -0.182 * sin(a) -
        0.067 * sin(2 * a + phase) -
        0.077 * cos(7 * u + v * 5 + time * 0.8);
      const deep = z * (0.28 + 0.28 * cos(u * 8.6 - time * 0.6));
      const d = (u - x) * 6;
      const pull = (cursor * (0.5 - y) * 5) / (1 + d * d);
      const offset =
        swell * (carrier + deep + 0.062 * sin(9 * v + u * 5.8 - time * 0.85));
      const h =
        0.48 +
        Math.tanh((offset * (0.98 + level * 0.21) * opening - pull) * 2.1) *
          0.48;
      const px = step * (i + v * 0.5) + z * width * 0.04 * sin(u * 7.6 + phase);
      const py = height * h;
      ctx.globalAlpha = Math.max(
        0,
        Math.min(1, strength * (0.81 + 0.19 * cos(a + phase))),
      );
      ctx.fillRect(px, py, size, size);
    }
  }
  ctx.globalAlpha = 1;
}

export function SoundField({ still, busy }: { still: boolean; busy: boolean }) {
  const level = useContext(PlaybackLevel);
  const node = useRef<HTMLCanvasElement>(null);
  const phase = useRef(0);
  const intro = useRef(0);
  useEffect(() => {
    const canvas = node.current!;
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0,
      height = 0,
      last = 0,
      frame = 0,
      inView = true;
    let amplitude = 0,
      x = 0.63,
      y = 0.5,
      targetX = x,
      targetY = y,
      strength = 0,
      target = 0;
    function draw(now: number) {
      if (!inView || document.hidden) return;
      const animated = !still && !reduced.matches;
      if (animated) frame = requestAnimationFrame(draw);
      if (last && now - last < 31) return;
      const dt = last ? Math.min(0.09, (now - last) / 1000) : 0;
      last = now;
      if (animated) phase.current += dt * (busy ? 1.65 : 0.94);
      intro.current = animated ? Math.min(1, intro.current + dt * 0.99) : 1;
      const opening = 1 - 0.78 * (1 - intro.current) ** 3;
      const peak = level?.current || 0;
      amplitude +=
        (peak - amplitude) * (1 - Math.exp(-dt * (peak > amplitude ? 14 : 6)));
      const ease = 1 - Math.exp(-dt * 6);
      x += ease * (targetX - x);
      y += ease * (targetY - y);
      strength += ease * (target - strength);
      paint(
        ctx!,
        width,
        height,
        phase.current,
        x,
        y,
        animated ? strength : 0,
        animated ? amplitude : 0,
        opening,
      );
    }
    function refresh() {
      cancelAnimationFrame(frame);
      last = 0;
      draw(performance.now());
    }
    function resize() {
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      const ratio = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      ctx!.setTransform(ratio, 0, 0, ratio, 0, 0);
      refresh();
    }
    function point(e: PointerEvent) {
      if (e.pointerType === "touch") return;
      const rect = canvas.getBoundingClientRect();
      targetX = (e.clientX - rect.left) / rect.width;
      targetY = (e.clientY - rect.top) / rect.height;
      target = 1;
    }
    function leave() {
      target = 0;
    }
    const sizeObserver = new ResizeObserver(resize);
    const viewObserver = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      refresh();
    });
    viewObserver.observe(canvas);
    sizeObserver.observe(canvas);
    reduced.addEventListener("change", refresh);
    document.addEventListener("visibilitychange", refresh);
    canvas.addEventListener("pointermove", point);
    canvas.addEventListener("pointerleave", leave);
    return () => {
      cancelAnimationFrame(frame);
      sizeObserver.disconnect();
      viewObserver.disconnect();
      reduced.removeEventListener("change", refresh);
      document.removeEventListener("visibilitychange", refresh);
      canvas.removeEventListener("pointermove", point);
      canvas.removeEventListener("pointerleave", leave);
    };
  }, [still, busy, level]);
  return <canvas aria-hidden="true" className="sound-field" ref={node} />;
}
