export function initSkyCanvas() {
  const canvas = document.getElementById("sky-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d", { alpha: false });

  let w = 0;
  let h = 0;
  let cachedKey = "";
  const cacheCanvas = document.createElement("canvas");
  const cacheCtx = cacheCanvas.getContext("2d");

  const nodes = Array.from({ length: 18 }, () => ({
    x: Math.random(),
    y: Math.random(),
    vx: (Math.random() - 0.5) * 0.00024,
    vy: (Math.random() - 0.5) * 0.00024,
    r: 10 + Math.random() * 12,
  }));

  const pulses = Array.from({ length: 4 }, (_, i) => ({
    idx: i,
    t: Math.random(),
    speed: 0.007 + Math.random() * 0.004,
  }));

  const streaks = Array.from({ length: 4 }, () => ({
    x: Math.random(),
    y: Math.random() * 0.4,
    len: 70 + Math.random() * 80,
    speed: 0.0045 + Math.random() * 0.0035,
    alpha: 0.28 + Math.random() * 0.4,
  }));

  const towers = Array.from({ length: 20 }, (_, i) => ({
    xFrac: i / 20,
    wFrac: 0.03 + ((i * 7) % 5) * 0.006,
    hFrac: 0.08 + ((i * 13) % 8) * 0.02,
  }));

  function drawHexPath(targetCtx, cx, cy, radius, rotation = 0) {
    targetCtx.beginPath();
    for (let i = 0; i < 6; i++) {
      const angle = (Math.PI / 3) * i - Math.PI / 6 + rotation;
      const px = cx + radius * Math.cos(angle);
      const py = cy + radius * Math.sin(angle);
      if (i === 0) targetCtx.moveTo(px, py);
      else targetCtx.lineTo(px, py);
    }
    targetCtx.closePath();
  }

  function rebuildStaticCache(isDark, isStudio) {
    cachedKey = `${w}x${h}-${isDark}-${isStudio}`;
    cacheCanvas.width = w;
    cacheCanvas.height = h;

    const grad = cacheCtx.createLinearGradient(0, 0, w, h);
    if (isDark) {
      grad.addColorStop(0, "#040D43");
      grad.addColorStop(0.55, "#0B1B66");
      grad.addColorStop(1, "#18338F");
    } else if (isStudio) {
      grad.addColorStop(0, "#E7EFFD");
      grad.addColorStop(0.5, "#F3F7FF");
      grad.addColorStop(1, "#FFFFFF");
    } else {
      grad.addColorStop(0, "#040D43");
      grad.addColorStop(0.42, "#2234B8");
      grad.addColorStop(0.78, "#6DA5FA");
      grad.addColorStop(1, "#EAF2FF");
    }
    cacheCtx.fillStyle = grad;
    cacheCtx.fillRect(0, 0, w, h);

    const r = 42;
    const dx = r * Math.sqrt(3);
    const dy = r * 1.5;
    const cols = Math.ceil(w / dx) + 2;
    const rows = Math.ceil(h / dy) + 2;
    cacheCtx.strokeStyle = isDark
      ? "rgba(29, 134, 255, 0.09)"
      : isStudio
        ? "rgba(60, 44, 218, 0.055)"
        : "rgba(255, 255, 255, 0.11)";
    cacheCtx.lineWidth = 0.9;
    cacheCtx.beginPath();
    for (let row = 0; row < rows; row++) {
      for (let col = 0; col < cols; col++) {
        const cx = col * dx + (row % 2 ? dx / 2 : 0);
        const cy = row * dy;
        for (let i = 0; i < 6; i++) {
          const angle = (Math.PI / 3) * i - Math.PI / 6;
          const px = cx + (r - 2) * Math.cos(angle);
          const py = cy + (r - 2) * Math.sin(angle);
          if (i === 0) cacheCtx.moveTo(px, py);
          else cacheCtx.lineTo(px, py);
        }
        cacheCtx.closePath();
      }
    }
    cacheCtx.stroke();
  }

  function resize() {
    w = canvas.width = window.innerWidth;
    h = canvas.height = window.innerHeight;
    cachedKey = "";
  }
  resize();
  window.addEventListener("resize", resize);

  function drawHexawareCrest(cx, cy, radius, time, isDark, isStudio) {
    const rot = time * 0.0002;
    const baseAlpha = isStudio ? (isDark ? 0.22 : 0.14) : 0.28;

    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(rot);
    ctx.setLineDash([7, 7]);
    ctx.strokeStyle = isDark ? `rgba(20, 203, 222, ${baseAlpha})` : `rgba(60, 44, 218, ${baseAlpha})`;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.arc(0, 0, radius * 1.24, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();

    drawHexPath(ctx, cx, cy, radius, -rot * 0.5);
    ctx.fillStyle = isDark ? "rgba(29, 134, 255, 0.05)" : "rgba(60, 44, 218, 0.04)";
    ctx.fill();
    ctx.strokeStyle = isDark ? `rgba(29, 134, 255, ${baseAlpha + 0.08})` : `rgba(60, 44, 218, ${baseAlpha + 0.06})`;
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.save();
    ctx.font = "800 12px 'Plus Jakarta Sans', sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = isDark ? `rgba(20, 203, 222, ${baseAlpha + 0.16})` : `rgba(4, 13, 67, ${baseAlpha + 0.12})`;
    ctx.fillText("HEXAWARE", cx, cy - 6);
    ctx.font = "700 8.5px 'Plus Jakarta Sans', sans-serif";
    ctx.fillStyle = isDark ? `rgba(255, 255, 255, ${baseAlpha + 0.1})` : `rgba(60, 44, 218, ${baseAlpha + 0.14})`;
    ctx.fillText("MAVPULSE · MAVERICKS", cx, cy + 9);
    ctx.restore();
  }

  function drawAuthSkyline(time, isDark) {
    const baseH = h;
    ctx.save();
    for (let i = 0; i < towers.length; i++) {
      const t = towers[i];
      const bx = t.xFrac * w;
      const bw = Math.max(28, t.wFrac * w);
      const bh = t.hFrac * h;
      const by = baseH - bh;
      ctx.fillStyle = isDark ? "rgba(8, 22, 76, 0.72)" : "rgba(4, 13, 67, 0.42)";
      ctx.fillRect(bx, by, bw - 3, bh);
      ctx.strokeStyle = "rgba(20, 203, 222, 0.24)";
      ctx.lineWidth = 1;
      ctx.strokeRect(bx, by, bw - 3, bh);

      const pulse = 0.26 + 0.3 * Math.sin(time * 0.002 + i);
      ctx.fillStyle = `rgba(20, 203, 222, ${pulse.toFixed(2)})`;
      for (let wy = by + 12; wy < baseH - 12; wy += 18) {
        ctx.fillRect(bx + 6, wy, Math.max(6, bw - 16), 3);
      }
    }
    ctx.restore();
  }

  function frame(time) {
    if (document.hidden) {
      requestAnimationFrame(frame);
      return;
    }

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const isStudio = document.body.classList.contains("studio-mode");
    const isAuthVisible = !document.getElementById("view-auth")?.classList.contains("hidden");

    const nextKey = `${w}x${h}-${isDark}-${isStudio}`;
    if (cachedKey !== nextKey) rebuildStaticCache(isDark, isStudio);
    ctx.drawImage(cacheCanvas, 0, 0);

    if (isAuthVisible) {
      for (const s of streaks) {
        s.x += s.speed;
        s.y += s.speed * 0.48;
        if (s.x > 1.2 || s.y > 0.78) {
          s.x = -0.15 + Math.random() * 0.5;
          s.y = Math.random() * 0.25;
        }
        const sx = s.x * w;
        const sy = s.y * h;
        const sGrad = ctx.createLinearGradient(sx, sy, sx - s.len, sy - s.len * 0.48);
        sGrad.addColorStop(0, `rgba(20, 203, 222, ${s.alpha})`);
        sGrad.addColorStop(1, "rgba(20, 203, 222, 0)");
        ctx.strokeStyle = sGrad;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.lineTo(sx - s.len, sy - s.len * 0.48);
        ctx.stroke();
      }
      drawAuthSkyline(time, isDark);
      drawHexawareCrest(w * 0.16, h * 0.28, 72, time, isDark, false);
      drawHexawareCrest(w * 0.84, h * 0.28, 72, time, isDark, false);
    } else {
      drawHexawareCrest(w - 110, h - 100, 70, time, isDark, true);
    }

    for (const n of nodes) {
      n.x += n.vx;
      n.y += n.vy;
      if (n.x < 0.02 || n.x > 0.98) n.vx *= -1;
      if (n.y < 0.02 || n.y > 0.98) n.vy *= -1;
    }

    const edges = [];
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const dx = (nodes[i].x - nodes[j].x) * w;
        const dy = (nodes[i].y - nodes[j].y) * h;
        const dist = Math.hypot(dx, dy);
        if (dist < 220) {
          const alpha = (1 - dist / 220) * (isStudio ? (isDark ? 0.2 : 0.14) : 0.24);
          ctx.strokeStyle = isDark
            ? `rgba(20, 203, 222, ${alpha.toFixed(2)})`
            : isStudio
              ? `rgba(60, 44, 218, ${alpha.toFixed(2)})`
              : `rgba(255, 255, 255, ${alpha.toFixed(2)})`;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(nodes[i].x * w, nodes[i].y * h);
          ctx.lineTo(nodes[j].x * w, nodes[j].y * h);
          ctx.stroke();
          edges.push([nodes[i], nodes[j]]);
        }
      }
    }

    if (edges.length) {
      for (const p of pulses) {
        p.t += p.speed;
        if (p.t >= 1) {
          p.t = 0;
          p.idx = Math.floor(Math.random() * edges.length);
        }
        const [a, b] = edges[p.idx % edges.length];
        const px = (a.x + (b.x - a.x) * p.t) * w;
        const py = (a.y + (b.y - a.y) * p.t) * h;
        ctx.fillStyle = isStudio && !isDark ? "rgba(60, 44, 218, 0.72)" : "rgba(20, 203, 222, 0.9)";
        ctx.beginPath();
        ctx.arc(px, py, 2.4, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    ctx.strokeStyle = isDark
      ? "rgba(29, 134, 255, 0.28)"
      : isStudio
        ? "rgba(60, 44, 218, 0.2)"
        : "rgba(255, 255, 255, 0.34)";
    ctx.fillStyle = isDark
      ? "rgba(60, 44, 218, 0.12)"
      : isStudio
        ? "rgba(29, 134, 255, 0.05)"
        : "rgba(60, 44, 218, 0.09)";
    ctx.lineWidth = 1.1;
    for (const n of nodes) {
      drawHexPath(ctx, n.x * w, n.y * h, n.r);
      ctx.fill();
      ctx.stroke();
    }

    requestAnimationFrame(frame);
  }

  requestAnimationFrame(frame);
}
