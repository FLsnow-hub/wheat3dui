import { $, $$, icon, iconButton, esc, fmt, samplePath, request, taskURL, download } from './common.js'

const cached = new Map()
export function sampleCloud(sample) {
  const path = samplePath(sample)
  if (!cached.has(path))
    cached.set(
      path,
      fetch(path)
        .then(async (res) => {
          if (!res.ok) throw new Error('样本载入失败')
          const rows = (await res.text()).split('end_header')[1].trim().split(/\r?\n/)
          const data = new Float32Array(rows.length * 6)
          const min = [Infinity, Infinity, Infinity],
            max = [-Infinity, -Infinity, -Infinity]
          rows.forEach((row, i) => {
            const v = row.trim().split(/\s+/).map(Number)
            for (let k = 0; k < 3; k++) {
              min[k] = Math.min(v[k], min[k])
              max[k] = Math.max(v[k], max[k])
              data[i * 6 + k] = v[k]
              data[i * 6 + k + 3] = v[k + 3] / 255
            }
          })
          const span = Math.max(...max.map((v, i) => v - min[i]))
          for (let i = 0; i < data.length; i += 6)
            for (let k = 0; k < 3; k++) data[i + k] -= (min[k] + max[k]) / 2
          return prepare(data, span, 'Z')
        })
        .catch((e) => {
          cached.delete(path)
          throw e
        }),
    )
  return cached.get(path)
}
export async function taskCloud(task, variant = 'raw') {
  const res = await request(taskURL(task.taskId) + '/preview/' + variant)
  const span = Math.max(...Object.values(task.dimensions || {})) || 1
  return prepare(new Float32Array(await res.arrayBuffer()), span, task.verticalAxis)
}

// Express all variants of a task in the same frame. Yaw and pitch are shared by both panes.
function prepare(data, span, axis) {
  const vertical = Math.max(0, 'XYZ'.indexOf(axis || 'Z'))
  const a = (vertical + 1) % 3,
    b = (vertical + 2) % 3
  const count = data.length / 6
  const coords = new Float32Array(count * 3),
    rgb = new Uint8ClampedArray(count * 3),
    ramp = new Uint8ClampedArray(count * 3)
  for (let i = 0, j = 0; i < data.length; i += 6, j += 3) {
    coords[j] = data[i + a] / span
    coords[j + 1] = data[i + b] / span
    coords[j + 2] = data[i + vertical] / span
    for (let k = 0; k < 3; k++) rgb[j + k] = data[i + 3 + k] * 255
  }
  for (let j = 0; j < coords.length; j += 3) {
    const t = Math.max(0, Math.min(1, coords[j + 2] + 0.5))
    const lum = 0.83 + 0.17 * Math.sin(j * 1.23)
    ramp[j] = (49 + 212 * t * t) * lum
    ramp[j + 1] = (195 + 56 * Math.sin(t * 3)) * lum
    ramp[j + 2] = (215 - 147 * t) * lum
  }
  return { coords, rgb: data[3] < 0 ? null : rgb, ramp, labels: ['XYZ'[a], 'XYZ'[b], 'XYZ'[vertical]], count }
}

const clamp = (n, min, max) => Math.max(min, Math.min(max, n))
export function mountViewer(host, { compact = false, onChange } = {}) {
  host.classList.add('cloud')
  host.classList.toggle('compact', compact)
  host.innerHTML = `<div class="panes"></div><div class="camera">
    ${iconButton('rotate-3d', '自动旋转', 'data-action="rotate" aria-pressed="false"')}
    ${iconButton('zoom-in', '放大', 'data-action="in"')}
    ${iconButton('zoom-out', '缩小', 'data-action="out"')}
    ${iconButton('rotate-ccw', '复位视角', 'data-action="reset"')}
  </div>`
  const panes = $('.panes', host),
    rotate = $('[data-action=rotate]', host)
  let yaw,
    pitch,
    zoom,
    mode,
    views = [],
    spin = false,
    raf = 0,
    previous = 0,
    visible = true,
    original = false
  const reset = () => {
    yaw = -0.58
    pitch = 0.18
    zoom = compact ? 1.06 : 1
    mode = 'orbit'
  }
  reset()
  function schedule() {
    if (!raf) raf = requestAnimationFrame(draw)
  }
  const resize = new ResizeObserver(schedule)
  resize.observe(panes)
  const watch = new IntersectionObserver(([e]) => {
    visible = e.isIntersecting
    if (visible) schedule()
  })
  watch.observe(host)
  function draw(now) {
    raf = 0
    if (!host.isConnected) return
    if (spin) {
      yaw += 0.00038 * Math.min(now - previous, 50)
      previous = now
    }
    for (const v of views) if (v.points) render(v, yaw, pitch, zoom, original, compact)
    if (spin && visible) schedule()
  }
  function stop() {
    spin = false
    rotate.setAttribute('aria-pressed', 'false')
  }
  function action(name) {
    if (name === 'rotate') {
      spin = !spin
      rotate.setAttribute('aria-pressed', String(spin))
      mode = 'orbit'
    } else {
      stop()
      if (name === 'reset') reset()
      if (name === 'in' || name === 'out') zoom = clamp(zoom * (name === 'in' ? 1.2 : 1 / 1.2), 0.35, 8)
      if (['front', 'side', 'top'].includes(name)) {
        mode = name
        yaw = name === 'side' ? Math.PI / 2 : 0
        pitch = name === 'top' ? Math.PI / 2 : 0
      }
    }
    onChange?.(mode)
    schedule()
  }
  $$('.camera button', host).forEach((btn) => (btn.onclick = () => action(btn.dataset.action)))
  function bind(canvas) {
    const touches = new Map()
    const gap = () => {
      const [p, q] = touches.values()
      return Math.hypot(p.clientX - q.clientX, p.clientY - q.clientY)
    }
    function drag(dx, dy) {
      stop()
      mode = 'orbit'
      yaw += dx * 0.009
      pitch = clamp(pitch + dy * 0.009, -Math.PI / 2, Math.PI / 2)
      onChange?.(mode)
      schedule()
    }
    canvas.onpointerdown = (e) => {
      if (e.button !== 0) return
      canvas.setPointerCapture(e.pointerId)
      touches.set(e.pointerId, e)
    }
    canvas.onpointermove = (e) => {
      const last = touches.get(e.pointerId)
      if (!last) return
      const prior = touches.size === 2 ? gap() : 0
      touches.set(e.pointerId, e)
      if (prior) {
        zoom = clamp((zoom * gap()) / prior, 0.35, 8)
        schedule()
      } else drag(e.clientX - last.clientX, e.clientY - last.clientY)
    }
    canvas.onlostpointercapture = (e) => touches.delete(e.pointerId)
    canvas.ondblclick = () => action('reset')
    canvas.addEventListener(
      'wheel',
      (e) => {
        if (compact && document.activeElement !== canvas) return
        e.preventDefault()
        zoom = clamp(zoom * Math.exp(clamp(-e.deltaY * 0.0018, -0.3, 0.3)), 0.35, 8)
        schedule()
      },
      { passive: false },
    )
    canvas.onkeydown = (e) => {
      const movement = { ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -12], ArrowDown: [0, 12] }[
        e.key
      ]
      const cmd = { '+': 'in', '=': 'in', '-': 'out', 0: 'reset', ' ': 'rotate' }[e.key]
      if (movement || cmd) {
        e.preventDefault()
        movement ? drag(...movement) : action(cmd)
      }
    }
  }
  function show(entries) {
    panes.replaceChildren()
    views = entries.map(({ label, cloud }) => {
      const wrap = document.createElement('div')
      wrap.className = 'cloud-pane'
      wrap.innerHTML = `<canvas tabindex="0" aria-label="${esc(label)}，拖动或方向键旋转，加减键缩放，0 复位"></canvas>
        <div class="cloud-label">${esc(label)}<small></small></div><div class="cloud-wait"><span class="spin"></span></div>`
      panes.append(wrap)
      const canvas = $('canvas', wrap)
      const view = { canvas, label, ctx: canvas.getContext('2d', { alpha: false }) }
      bind(canvas)
      cloud
        .then((points) => {
          if (!wrap.isConnected) return
          view.points = points
          $('.cloud-wait', wrap).remove()
          $('small', wrap).textContent = fmt(points.count) + ' 点'
          schedule()
        })
        .catch((e) => {
          $('.cloud-wait', wrap).textContent = e.message || '加载失败'
        })
      return view
    })
    schedule()
  }
  function capture() {
    const out = document.createElement('canvas')
    if (views.some((v) => !v.points)) return false
    out.width = views.reduce((s, v) => s + v.canvas.width, 0)
    out.height = views[0].canvas.height
    const ctx = out.getContext('2d')
    let x = 0
    for (const v of views) {
      ctx.drawImage(v.canvas, x, 0)
      ctx.fillStyle = 'white'
      ctx.font = 'bold 16px sans-serif'
      ctx.fillText(v.label + '  /  ' + fmt(v.points.count) + ' 点', x + 18, 30)
      x += v.canvas.width
    }
    out.toBlob((blob) => download(blob, 'Wheat3D-' + Date.now() + '.png'))
    return true
  }
  function destroy() {
    stop()
    cancelAnimationFrame(raf)
    resize.disconnect()
    watch.disconnect()
    views = []
  }
  return {
    show,
    action,
    capture,
    destroy,
    color(value) {
      original = value
      schedule()
    },
  }
}

// Orthographic projection and a depth buffer work on both WebGL and CPU-only devices.
function render(view, yaw, pitch, zoom, original, compact) {
  const { canvas: c, ctx, points: p } = view
  const d = Math.min(devicePixelRatio || 1, 2)
  const w = Math.round(c.clientWidth * d),
    h = Math.round(c.clientHeight * d)
  if (!w || !h) return
  if (c.width !== w || c.height !== h || !view.depth) {
    c.width = w
    c.height = h
    view.depth = new Float32Array(w * h)
    view.pixels = ctx.createImageData(w, h)
    const g = ctx.createRadialGradient(w * 0.5, h * 0.47, 0, w * 0.5, h * 0.47, Math.max(w, h) * 0.75)
    g.addColorStop(0, '#193e34')
    g.addColorStop(1, '#0b1f1d')
    ctx.fillStyle = g
    ctx.fillRect(0, 0, w, h)
    const unit = h * 0.155
    ctx.beginPath()
    for (let i = -22; i <= 22; i++) {
      ctx.moveTo(w / 2 + i * unit, h * 0.55)
      ctx.lineTo(w / 2 + (i - 5) * unit, h * 1.02)
      ctx.moveTo(w / 2 + i * unit, h * 0.55)
      ctx.lineTo(w / 2 + (i + 5) * unit, h * 1.02)
    }
    const line = ctx.createLinearGradient(0, h * 0.55, 0, h)
    line.addColorStop(0, '#94d7b400')
    line.addColorStop(0.78, '#94d7b429')
    line.addColorStop(1, '#94d7b419')
    ctx.strokeStyle = line
    ctx.lineWidth = 0.7 * d
    ctx.stroke()
    view.bg = ctx.getImageData(0, 0, w, h).data
  }
  const { pixels, depth } = view,
    bytes = pixels.data
  bytes.set(view.bg)
  depth.fill(-Infinity)
  const cs = Math.cos(yaw),
    sn = Math.sin(yaw),
    ct = Math.cos(pitch),
    st = Math.sin(pitch)
  const scale = Math.min(w * 0.93, h * 0.86) * zoom
  const colors = original && p.rgb ? p.rgb : p.ramp,
    xyz = p.coords
  const radius = clamp((compact ? 0.87 : 1.03) * d * Math.sqrt(zoom), 0.88, 4.5)
  for (let i = 0; i < xyz.length; i += 3) {
    const side = xyz[i] * cs - xyz[i + 1] * sn,
      back = xyz[i] * sn + xyz[i + 1] * cs
    const x = w * 0.5 + side * scale,
      y = h * 0.51 - (xyz[i + 2] * ct + back * st) * scale
    const z = xyz[i + 2] * st - back * ct
    const lum = clamp(1 + z * 0.57, 0.6, 1.22)
    if (x < 0 || x >= w || y < 0 || y >= h) continue
    for (let b = Math.max(0, Math.ceil(y - radius)); b <= Math.min(h - 1, y + radius); b++) {
      for (let a = Math.max(0, Math.ceil(x - radius)); a <= Math.min(w - 1, x + radius); a++) {
        const j = b * w + a
        if (depth[j] >= z || (a - x) ** 2 + (b - y) ** 2 > radius * radius) continue
        depth[j] = z
        bytes[j * 4] = colors[i] * lum
        bytes[j * 4 + 1] = colors[i + 1] * lum
        bytes[j * 4 + 2] = colors[i + 2] * lum
      }
    }
  }
  ctx.putImageData(pixels, 0, 0)
  ctx.save()
  ctx.scale(d, d)
  ctx.translate(36, h / d - 35)
  ctx.lineWidth = 1.4
  ctx.font = '10px Inter, sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const axes = [
    [cs, -sn * st, '#ffb997'],
    [-sn, -cs * st, '#9cdbfa'],
    [0, -ct, '#bcf590'],
  ]
  axes.forEach(([x, y, color], k) => {
    if (Math.hypot(x, y) < 0.22) return
    ctx.beginPath()
    ctx.moveTo(0, 0)
    ctx.lineTo(x * 17, y * 17)
    ctx.strokeStyle = ctx.fillStyle = color
    ctx.stroke()
    ctx.fillText(p.labels[k], x * 24, y * 24)
  })
  ctx.restore()
}
